"""Procesamiento de documentos: cola en PostgreSQL consumida por el worker.

Ciclo de un trabajo (`processing_jobs`):

    queued ──reservar──► running ──éxito──► succeeded   (factura: needs_review)
                           │
                           ├─ fallo permanente ─► failed (documento ilegible, sin OCR…)
                           └─ fallo temporal ──► queued con espera creciente, hasta
                                                 max_attempts; después failed

La reserva usa `FOR UPDATE SKIP LOCKED`: varios workers pueden consumir la misma
cola sin bloquearse ni procesar dos veces el mismo trabajo.

El worker usa la conexión privilegiada (no hay usuario en la petición), así que
todas las consultas filtran explícitamente por organización y documento.
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass

from sqlalchemy import delete, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import ExtractionRecord, Invoice, InvoiceTax
from app.db.session import Database
from app.domain.validation import InvoiceValues, TaxValues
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


@dataclass(frozen=True)
class Analysis:
    document: DocumentText
    result: ExtractionResult
    duration_ms: int


def analyze(data: bytes, mime_type: str, ocr: OcrEngine, settings: Settings) -> Analysis:
    """Texto + extracción + verificación de evidencias. Código síncrono (CPU)."""
    started = time.perf_counter()
    document = extract_text(
        data, mime_type, ocr, max_ocr_pages=settings.ocr_max_pages, dpi=settings.ocr_dpi
    )
    result = enforce_evidence(RulesExtractor().extract(document), document.numbered_lines())
    return Analysis(document, result, round((time.perf_counter() - started) * 1000))


class Processor:
    def __init__(
        self,
        db: Database,
        storage: StorageClient,
        settings: Settings,
        ocr: OcrEngine,
        worker_id: str,
    ) -> None:
        self.db = db
        self.storage = storage
        self.settings = settings
        self.ocr = ocr
        self.worker_id = worker_id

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
                asyncio.to_thread(analyze, data, row.mime_type, self.ocr, self.settings),
                timeout=self.settings.worker_job_timeout_seconds,
            )
            await self._save(job, analysis)
            logger.info(
                "Documento procesado",
                extra={**log, "ms": analysis.duration_ms, "source": analysis.document.source},
            )
        except DocumentUnreadableError as exc:
            logger.info("Documento ilegible", extra={**log, "code": exc.code})
            await self._fail(job, exc.code, exc.message, retry=False)
        except Exception as exc:  # temporal o inesperado: se reintenta con espera
            logger.exception("Error al procesar el documento", extra=log, exc_info=exc)
            code = "timeout" if isinstance(exc, TimeoutError) else "processing_error"
            await self._fail(job, code, GENERIC_FAILURE, retry=True)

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
