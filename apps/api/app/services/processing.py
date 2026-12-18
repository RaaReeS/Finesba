"""Procesamiento de documentos: cola en PostgreSQL consumida por el worker.

Ciclo de un trabajo (`processing_jobs`):

    queued ──reservar──► running ──éxito──► succeeded   (factura: needs_review)
                           │
                           ├─ fallo permanente ─► failed (documento ilegible, sin OCR…)
                           └─ fallo temporal ──► queued con espera creciente, hasta
                                                 max_attempts; después failed

La reserva usa `FOR UPDATE SKIP LOCKED`: varios workers pueden consumir la misma
cola sin bloquearse ni procesar dos veces el mismo trabajo.

Lectura de un documento: texto (PDF u OCR) → reglas → si la persona que lo subió
eligió un modelo de IA (y, si es externo, dio su consentimiento), y no se superan
los límites de la organización, el modelo lee la factura y las reglas completan
los huecos. Si el modelo falla, se usan las reglas y se anota el motivo: la
factura nunca se queda sin leer por culpa de un servicio externo.

El worker usa la conexión privilegiada (no hay usuario en la petición), así que
todas las consultas filtran explícitamente por organización y documento.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from datetime import time as dt_time
from decimal import Decimal

from sqlalchemy import delete, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import ExtractionRecord, Invoice, InvoiceTax
from app.db.session import Database
from app.domain.dates import MADRID, local_today
from app.domain.validation import InvoiceValues, TaxValues
from app.extraction.llm.clients import LlmClient, LlmError, ProviderId
from app.extraction.llm.extractor import SYSTEM_PROMPT, extract_with_llm, merge
from app.extraction.llm.providers import (
    AiProvider,
    ProviderInfo,
    catalog,
    cost_eur,
    estimate_cost,
)
from app.extraction.rules import RulesExtractor
from app.extraction.schema import ExtractionResult, enforce_evidence
from app.pipeline.text import DocumentText, DocumentUnreadableError, OcrEngine, extract_text
from app.services import audit
from app.services.invoices import compute_alerts, store_alerts
from app.storage.client import StorageClient

logger = logging.getLogger(__name__)

MAX_RAW_TEXT = 200_000
GENERIC_FAILURE = "No se ha podido procesar el documento. Puedes volver a intentarlo."

_CLAIM = text(
    """
    update processing_jobs
       set status = 'running', attempt = attempt + 1, locked_at = now(), locked_by = :worker,
           started_at = coalesce(started_at, now()), error_code = null, error_message = null
     where id = (
           select id from processing_jobs
            where status = 'queued' and run_after <= now()
              and (cast(:document as uuid) is null or document_id = cast(:document as uuid))
            order by run_after, created_at
            for update skip locked
            limit 1)
    returning id, organization_id, document_id, attempt, max_attempts
    """
)

# Trabajos "running" cuyo worker murió (reinicio, OOM…): se devuelven a la cola
# o se dan por fallidos si ya agotaron los intentos.
_REAP = text(
    """
    update processing_jobs
       set status = case when attempt >= max_attempts then 'failed'::job_status
                         else 'queued'::job_status end,
           locked_at = null, locked_by = null,
           error_code = case when attempt >= max_attempts then 'stale' else error_code end,
           error_message = case when attempt >= max_attempts then :message else error_message end,
           finished_at = case when attempt >= max_attempts then now() else finished_at end
     where status = 'running' and locked_at < now() - make_interval(secs => :seconds)
    returning document_id, organization_id, status
    """
)


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    organization_id: uuid.UUID
    document_id: uuid.UUID
    attempt: int
    max_attempts: int


# Crea el cliente de un proveedor configurado (en tests, uno simulado).
LlmFactory = Callable[[ProviderId], LlmClient]


@dataclass(frozen=True)
class Analysis:
    document: DocumentText
    result: ExtractionResult
    duration_ms: int
    requested_provider: AiProvider = "rules"
    fallback_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_eur: Decimal = Decimal(0)


def read_with_rules(
    data: bytes, mime_type: str, ocr: OcrEngine, settings: Settings
) -> tuple[DocumentText, ExtractionResult]:
    """Texto + extracción por reglas + verificación de evidencias. Síncrono (CPU)."""
    document = extract_text(
        data, mime_type, ocr, max_ocr_pages=settings.ocr_max_pages, dpi=settings.ocr_dpi
    )
    result = enforce_evidence(RulesExtractor().extract(document), document.numbered_lines())
    return document, result


class Processor:
    def __init__(
        self,
        db: Database,
        storage: StorageClient,
        settings: Settings,
        ocr: OcrEngine,
        worker_id: str,
        llm: LlmFactory | None = None,
    ) -> None:
        self.db = db
        self.storage = storage
        self.settings = settings
        self.ocr = ocr
        self.worker_id = worker_id
        self.llm = llm  # None: solo reglas

    async def reap_stale(self) -> int:
        async with self.db.admin_session() as session:
            rows = (
                await session.execute(
                    _REAP,
                    {
                        "seconds": self.settings.worker_stale_after_seconds,
                        "message": GENERIC_FAILURE,
                    },
                )
            ).all()
            for document_id, org_id, status in rows:
                await _set_invoice_status(
                    session,
                    org_id,
                    document_id,
                    "failed" if status == "failed" else "pending_processing",
                )
            await session.commit()
        if rows:
            logger.warning("Trabajos bloqueados recuperados", extra={"jobs": len(rows)})
        return len(rows)

    async def claim(self, document_id: uuid.UUID | None = None) -> ClaimedJob | None:
        """Reserva el siguiente trabajo (o el de un documento concreto: soporte y tests)."""
        async with self.db.admin_session() as session:
            params = {"worker": self.worker_id, "document": document_id}
            row = (await session.execute(_CLAIM, params)).first()
            if row is None:
                await session.rollback()
                return None
            job = ClaimedJob(*row)
            await _set_invoice_status(session, job.organization_id, job.document_id, "processing")
            await session.commit()
        return job

    async def run_once(self, document_id: uuid.UUID | None = None) -> bool:
        """Procesa un trabajo si hay alguno en cola. Devuelve si lo había."""
        job = await self.claim(document_id)
        if job is None:
            return False
        await self.process(job)
        return True

    async def process(self, job: ClaimedJob) -> None:
        log = {"job": str(job.id), "document": str(job.document_id), "attempt": job.attempt}
        try:
            async with self.db.admin_session() as session:
                row = (
                    await session.execute(
                        text(
                            "select storage_path, mime_type from documents "
                            "where id = :d and organization_id = :o"
                        ),
                        {"d": job.document_id, "o": job.organization_id},
                    )
                ).first()
            if row is None:
                logger.info("El documento se eliminó antes de procesarse", extra=log)
                return
            data = await self.storage.download(row.storage_path)
            analysis = await asyncio.wait_for(
                self.analyze(job, data, row.mime_type),
                timeout=self.settings.worker_job_timeout_seconds,
            )
            await self._save(job, analysis)
            logger.info(
                "Documento procesado",
                extra={
                    **log,
                    "ms": analysis.duration_ms,
                    "source": analysis.document.source,
                    "provider": analysis.result.provider,
                    "fallback": analysis.fallback_reason,
                },
            )
        except DocumentUnreadableError as exc:
            logger.info("Documento ilegible", extra={**log, "code": exc.code})
            await self._fail(job, exc.code, exc.message, retry=False)
        except Exception as exc:  # temporal o inesperado: se reintenta con espera
            logger.exception("Error al procesar el documento", extra=log, exc_info=exc)
            code = "timeout" if isinstance(exc, TimeoutError) else "processing_error"
            await self._fail(job, code, GENERIC_FAILURE, retry=True)

    async def analyze(self, job: ClaimedJob, data: bytes, mime_type: str) -> Analysis:
        started = time.perf_counter()
        document, rules = await asyncio.to_thread(
            read_with_rules, data, mime_type, self.ocr, self.settings
        )

        def elapsed() -> int:
            return round((time.perf_counter() - started) * 1000)

        def with_rules(requested: AiProvider, reason: str | None) -> Analysis:
            return Analysis(document, rules, elapsed(), requested, reason)

        requested, info, reason = await self._choice(job)
        if info is None or self.llm is None:
            return with_rules(requested, reason)
        prompt_chars = len(SYSTEM_PROMPT) + min(
            len(document.text), self.settings.ai_max_input_chars
        )
        reason = await self._limits(job.organization_id, info, prompt_chars)
        if reason:
            return with_rules(requested, reason)
        try:
            llm = await extract_with_llm(
                self.llm(info.id), document, max_chars=self.settings.ai_max_input_chars
            )
        except LlmError as exc:
            # Sin detalles del error en la factura: pueden incluir datos de la respuesta.
            logger.warning(
                "El proveedor de IA falló; se leen con reglas",
                extra={"job": str(job.id), "provider": info.id, "reason": exc.reason},
            )
            return with_rules(requested, exc.reason)
        # Si el proveedor no informa de los tokens, se cobra la estimación máxima.
        input_tokens = llm.input_tokens
        output_tokens = llm.output_tokens
        cost = (
            cost_eur(info, input_tokens, output_tokens)
            if input_tokens is not None and output_tokens is not None
            else estimate_cost(info, llm.prompt_chars, self.settings.ai_max_output_tokens)
        )
        return Analysis(
            document,
            merge(llm.result, rules),
            elapsed(),
            requested_provider=requested,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_eur=cost,
        )

    async def _choice(self, job: ClaimedJob) -> tuple[AiProvider, ProviderInfo | None, str | None]:
        """Proveedor elegido por quien subió el documento, si se puede usar."""
        async with self.db.admin_session() as session:
            row = (
                await session.execute(
                    text(
                        "select s.ai_provider, s.external_ai_consent_at from documents d "
                        "join user_settings s on s.user_id = d.uploaded_by "
                        "where d.id = :d and d.organization_id = :o"
                    ),
                    {"d": job.document_id, "o": job.organization_id},
                )
            ).first()
        if row is None:  # sin autor conocido (o sin preferencias): reglas
            return "rules", None, None
        requested: AiProvider = row.ai_provider
        if requested == "rules":
            return requested, None, None
        info = catalog(self.settings)[requested]
        if not info.configured or self.llm is None:
            return requested, None, "not_configured"
        if info.external and row.external_ai_consent_at is None:
            return requested, None, "no_consent"  # la base de datos ya lo impide; por si acaso
        return requested, info, None

    async def _limits(self, org_id: uuid.UUID, info: ProviderInfo, prompt_chars: int) -> str | None:
        """Límites de la organización: documentos al día y gasto del mes (hora de España)."""
        today = local_today()
        day_start = datetime.combine(today, dt_time.min, tzinfo=MADRID)
        month_start = datetime.combine(today.replace(day=1), dt_time.min, tzinfo=MADRID)
        async with self.db.admin_session() as session:
            row = (
                await session.execute(
                    text(
                        "select count(*) filter (where created_at >= :day) as today, "
                        "coalesce(sum(cost_eur), 0) as spent from extraction_results "
                        "where organization_id = :o and provider <> 'rules' "
                        "and created_at >= :month"
                    ),
                    {"o": org_id, "day": day_start, "month": month_start},
                )
            ).one()
        if row.today >= self.settings.ai_daily_documents:
            return "daily_limit"
        estimate = estimate_cost(info, prompt_chars, self.settings.ai_max_output_tokens)
        if estimate > 0 and row.spent + estimate > self.settings.ai_monthly_budget_eur:
            return "budget"
        return None

    async def _save(self, job: ClaimedJob, analysis: Analysis) -> None:
        data = analysis.result.data
        async with self.db.admin_session() as session:
            session.add(
                ExtractionRecord(
                    organization_id=job.organization_id,
                    job_id=job.id,
                    document_id=job.document_id,
                    provider=analysis.result.provider,
                    model=analysis.result.model,
                    text_source=analysis.document.source,
                    raw_text=analysis.document.text[:MAX_RAW_TEXT],
                    data=data.model_dump(mode="json"),
                    evidence={k: v.model_dump() for k, v in analysis.result.evidence.items()},
                    duration_ms=analysis.duration_ms,
                    input_tokens=analysis.input_tokens,
                    output_tokens=analysis.output_tokens,
                    cost_eur=analysis.cost_eur,
                    requested_provider=analysis.requested_provider,
                    fallback_reason=analysis.fallback_reason,
                )
            )
            # Borrador de la factura para la revisión. Una factura ya confirmada por
            # una persona nunca se sobrescribe.
            values = {
                name: getattr(data, name)
                for name in (
                    "invoice_number", "issue_date", "due_date", "supplier_name", "supplier_tax_id",
                    "supplier_iban", "customer_name", "customer_tax_id", "subtotal", "tax_total",
                    "withholding_total", "total",
                )
            }  # fmt: skip
            if data.currency:
                values["currency"] = data.currency
            invoice_id = await session.scalar(
                update(Invoice)
                .where(
                    Invoice.document_id == job.document_id,
                    Invoice.organization_id == job.organization_id,
                    Invoice.status != "validated",
                )
                .values(**values, status="needs_review")
                .returning(Invoice.id)
            )
            if invoice_id is not None:
                await session.execute(
                    delete(InvoiceTax).where(
                        InvoiceTax.invoice_id == invoice_id,
                        InvoiceTax.organization_id == job.organization_id,
                    )
                )
                # La tabla exige la cuota; la base puede faltar (la completa quien revisa).
                lines = [t for t in data.taxes if t.amount is not None]
                session.add_all(
                    InvoiceTax(
                        organization_id=job.organization_id,
                        invoice_id=invoice_id,
                        position=i,
                        kind=t.kind,
                        rate=t.rate,
                        base=t.base,
                        amount=t.amount,
                    )
                    for i, t in enumerate(lines)
                )
                await session.flush()
                draft = InvoiceValues(
                    **{k: v for k, v in values.items() if k in InvoiceValues.__dataclass_fields__},
                    taxes=tuple(TaxValues(t.kind, t.rate, t.base, t.amount) for t in lines),
                )
                alerts = await compute_alerts(session, job.organization_id, invoice_id, draft)
                await store_alerts(session, job.organization_id, invoice_id, alerts)
            await session.execute(
                text(
                    "update processing_jobs set status = 'succeeded', finished_at = now(), "
                    "locked_at = null, locked_by = null where id = :j"
                ),
                {"j": job.id},
            )
            audit.record(
                session,
                actor_id=None,
                organization_id=job.organization_id,
                action="document.processed",
                entity_type="document",
                entity_id=job.document_id,
                changes={
                    "provider": analysis.result.provider,
                    "requested_provider": analysis.requested_provider,
                    "fallback_reason": analysis.fallback_reason,
                    "cost_eur": str(analysis.cost_eur),
                    "text_source": analysis.document.source,
                    "fields_found": len(analysis.result.evidence),
                },
            )
            await session.commit()

    async def _fail(self, job: ClaimedJob, code: str, message: str, *, retry: bool) -> None:
        will_retry = retry and job.attempt < job.max_attempts
        async with self.db.admin_session() as session:
            if will_retry:
                delay = 30 * 2 ** (job.attempt - 1)  # 30 s, 60 s, 120 s…
                await session.execute(
                    text(
                        "update processing_jobs set status = 'queued', locked_at = null, "
                        "locked_by = null, error_code = :c, error_message = :m, "
                        "run_after = now() + make_interval(secs => :delay) where id = :j"
                    ),
                    {"c": code, "m": message, "delay": delay, "j": job.id},
                )
                await _set_invoice_status(
                    session, job.organization_id, job.document_id, "pending_processing"
                )
            else:
                await session.execute(
                    text(
                        "update processing_jobs set status = 'failed', finished_at = now(), "
                        "locked_at = null, locked_by = null, error_code = :c, error_message = :m "
                        "where id = :j"
                    ),
                    {"c": code, "m": message, "j": job.id},
                )
                await _set_invoice_status(session, job.organization_id, job.document_id, "failed")
            await session.commit()


async def _set_invoice_status(
    session: AsyncSession, org_id: uuid.UUID, document_id: uuid.UUID, status: str
) -> None:
    await session.execute(
        update(Invoice)
        .where(
            Invoice.document_id == document_id,
            Invoice.organization_id == org_id,
            Invoice.status != "validated",
        )
        .values(status=status)
    )
