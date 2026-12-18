"""Cuentas de demostración: alta con límites, carga de datos ficticios y borrado al caducar.

Aislamiento: cada visitante tiene su propia cuenta y organización (RLS como
cualquier otra cuenta), marcada como demo y con fecha de caducidad. No hay datos
compartidos entre visitantes ni acceso a cuentas reales.

Límites (contra abusos y costes): demos activas en total, altas por hora en total
y por visitante, documentos por demo, y solo extracción por reglas (sin IA de pago).
"""

import asyncio
import hashlib
import hmac
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

import httpx2 as httpx
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import (
    Category,
    Document,
    Invoice,
    InvoiceTax,
    Organization,
    ProcessingJob,
    Supplier,
)
from app.db.session import Database
from app.demo.data import CUSTOMER_NAME, DemoData, DemoInvoice, build
from app.demo.pdf import render
from app.domain.dates import MADRID, local_today
from app.services import audit
from app.services.accounts import purge_organization_files
from app.storage.client import StorageClient

logger = logging.getLogger(__name__)

DEMO_ORG_NAME = "Empresa Demo (datos ficticios)"
DEMO_USER_NAME = "Visitante de la demo"
UPLOAD_CONCURRENCY = 6


class DemoUnavailableError(AppError):
    status_code = 503
    code = "demo_unavailable"
    message = "La demostración no está disponible en este servidor."


class DemoBusyError(AppError):
    status_code = 503
    code = "demo_busy"
    message = "Ahora mismo hay demasiadas demostraciones activas. Inténtalo dentro de un rato."


class DemoRateLimitedError(AppError):
    status_code = 429
    code = "demo_rate_limited"
    message = "Se han creado varias demostraciones seguidas. Inténtalo dentro de un rato."

    def __init__(self) -> None:
        super().__init__()
        self.headers = {"Retry-After": "600"}


@dataclass(frozen=True)
class DemoAccount:
    email: str
    password: str
    expires_at: datetime


def client_hash(settings: Settings, client: str | None) -> str:
    """Resumen no reversible del visitante (su IP) con una clave del servidor."""
    key = settings.supabase_secret_key
    pepper = key.get_secret_value().encode() if key else b"finesba-demo"
    value = (client or "desconocido").strip().lower()[:100]
    return hmac.new(pepper, value.encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------------
# Alta
# ---------------------------------------------------------------------------------
async def _reserve(db: Database, settings: Settings, client: str | None) -> None:
    """Comprueba los límites y apunta el alta, de forma atómica entre procesos."""
    async with db.admin_session() as s:
        await s.execute(text("select pg_advisory_xact_lock(hashtext('finesba-demo-signup'))"))
        active = await s.scalar(
            text("select count(*) from organizations where is_demo and demo_expires_at > now()")
        )
        if (active or 0) >= settings.demo_max_active:
            raise DemoBusyError()
        hour_ago = datetime.now(UTC) - timedelta(hours=1)
        mine = client_hash(settings, client)
        total, own = (
            await s.execute(
                text(
                    "select count(*), count(*) filter (where client_hash = :c) "
                    "from demo_signups where created_at > :t"
                ),
                {"c": mine, "t": hour_ago},
            )
        ).one()
        if (
            total >= settings.demo_signups_per_hour
            or own >= settings.demo_signups_per_client_per_hour
        ):
            raise DemoRateLimitedError()
        await s.execute(text("insert into demo_signups (client_hash) values (:c)"), {"c": mine})
        await s.commit()


async def _create_auth_user(
    http: httpx.AsyncClient, settings: Settings
) -> tuple[uuid.UUID, str, str]:
    key = settings.supabase_secret_key
    if settings.supabase_url is None or key is None:
        raise DemoUnavailableError()
    email = f"demo-{secrets.token_hex(8)}@demo.finesba.test"
    password = secrets.token_urlsafe(24) + "aA1"
    response = await http.post(
        f"{str(settings.supabase_url).rstrip('/')}/auth/v1/admin/users",
        headers={"apikey": key.get_secret_value(), "Content-Type": "application/json"},
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"full_name": DEMO_USER_NAME},
            "app_metadata": {"demo": True},
        },
        timeout=15,
    )
    if response.status_code >= 400:
        logger.error(
            "No se pudo crear el usuario de la demo", extra={"status": response.status_code}
        )
        raise DemoUnavailableError()
    return uuid.UUID(response.json()["id"]), email, password


async def create_demo_account(
    db: Database,
    storage: StorageClient | None,
    settings: Settings,
    http: httpx.AsyncClient,
    client: str | None,
) -> DemoAccount:
    if not settings.demo_enabled or storage is None or not db.configured:
        raise DemoUnavailableError()
    await purge_expired_demos(db, storage, limit=20)
    await _reserve(db, settings, client)
    user_id, email, password = await _create_auth_user(http, settings)
    try:
        expires_at = await _seed(db, storage, settings, user_id)
    except BaseException:
        await _delete_demo_user(db, storage, user_id)
        raise
    logger.info("Demo creada", extra={"expires_at": expires_at.isoformat()})
    return DemoAccount(email, password, expires_at)


# ---------------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------------
async def _seed(
    db: Database, storage: StorageClient, settings: Settings, user_id: uuid.UUID
) -> datetime:
    today = local_today()
    data = build(today)
    expires_at = datetime.now(UTC) + timedelta(hours=settings.demo_ttl_hours)
    pdfs = await asyncio.to_thread(_render_all, data)

    async with db.admin_session() as s:
        org_id: uuid.UUID = (
            await s.execute(
                text("select default_organization_id from profiles where id = :u"), {"u": user_id}
            )
        ).scalar_one()
        org = await s.get(Organization, org_id)
        if org is None:
            raise DemoUnavailableError()
        org.is_demo = True
        org.demo_expires_at = expires_at
        org.name = DEMO_ORG_NAME
        org.tax_id = data.customer_tax_id

        categories = {
            slug: cid
            for cid, slug in (
                await s.execute(
                    select(Category.id, Category.slug).where(Category.organization_id.is_(None))
                )
            ).all()
        }
        suppliers: dict[str, uuid.UUID] = {}
        for sup in data.suppliers:
            row = Supplier(
                id=uuid.uuid4(),
                organization_id=org_id,
                name=sup.name,
                tax_id=sup.tax_id,
                iban=sup.iban,
                address=f"{sup.street}, {sup.city}",
                default_category_id=categories.get(sup.category_slug),
                notes="Proveedor ficticio de la demostración.",
            )
            s.add(row)
            suppliers[sup.key] = row.id
        await s.flush()

        paths = [f"{org_id}/{uuid.uuid4()}.pdf" for _ in data.invoices]
        await _upload_all(storage, list(zip(paths, pdfs, strict=True)))
        try:
            for inv, path, pdf in zip(data.invoices, paths, pdfs, strict=True):
                doc_id = uuid.UUID(path.split("/")[1].removesuffix(".pdf"))
                s.add(
                    Document(
                        id=doc_id,
                        organization_id=org_id,
                        uploaded_by=user_id,
                        storage_path=path,
                        original_filename=f"factura-{inv.number}.pdf",
                        mime_type="application/pdf",
                        size_bytes=len(pdf),
                        sha256=hashlib.sha256(pdf).hexdigest(),
                        page_count=1,
                    )
                )
                await s.flush()
                if inv.kind == "review":
                    # Pasa por el procesamiento real: el worker la leerá y comprobará.
                    s.add(Invoice(organization_id=org_id, document_id=doc_id, created_by=user_id))
                    s.add(ProcessingJob(organization_id=org_id, document_id=doc_id))
                else:
                    _add_confirmed(s, org_id, user_id, doc_id, inv, data, suppliers, categories)
            audit.record(
                s,
                actor_id=user_id,
                organization_id=org_id,
                action="demo.created",
                entity_type="organization",
                entity_id=org_id,
                changes={"invoices": len(data.invoices), "expires_at": expires_at.isoformat()},
            )
            await s.commit()
        except BaseException:
            await s.rollback()
            raise
    return expires_at


def _render_all(data: DemoData) -> list[bytes]:
    pdfs: list[bytes] = []
    for inv in data.invoices:
        if inv.copy_of is not None:  # duplicado exacto: el mismo archivo otra vez
            pdfs.append(pdfs[inv.copy_of])
        else:
            pdfs.append(render(inv, data.customer_tax_id))
    return pdfs


async def _upload_all(storage: StorageClient, files: list[tuple[str, bytes]]) -> None:
    gate = asyncio.Semaphore(UPLOAD_CONCURRENCY)

    async def one(path: str, data: bytes) -> None:
        async with gate:
            await storage.upload(path, data, "application/pdf")

    await asyncio.gather(*(one(path, data) for path, data in files))


def _add_confirmed(
    s: AsyncSession,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    doc_id: uuid.UUID,
    inv: DemoInvoice,
    data: DemoData,
    suppliers: dict[str, uuid.UUID],
    categories: dict[str, uuid.UUID],
) -> None:
    sup = inv.supplier
    invoice_id = uuid.uuid4()
    validated_on = min(inv.issue + timedelta(days=2), local_today())
    s.add(
        Invoice(
            id=invoice_id,
            organization_id=org_id,
            document_id=doc_id,
            status="validated",
            invoice_number=inv.number,
            issue_date=inv.issue,
            due_date=inv.due,
            supplier_id=suppliers[sup.key],
            supplier_name=sup.name,
            supplier_tax_id=sup.tax_id,
            supplier_iban=sup.iban,
            customer_name=CUSTOMER_NAME,
            customer_tax_id=data.customer_tax_id,
            currency="EUR",
            subtotal=inv.subtotal,
            tax_total=inv.vat,
            withholding_total=inv.irpf if inv.irpf_rate else None,
            total=inv.total,
            category_id=categories.get(sup.category_slug),
            payment_status=inv.payment,
            paid_at=inv.paid_at,
            tags=["demo"],
            validated_at=datetime.combine(validated_on, time(10), tzinfo=MADRID),
            validated_by=user_id,
            created_by=user_id,
        )
    )
    if inv.vat_rate:
        s.add(
            InvoiceTax(
                organization_id=org_id,
                invoice_id=invoice_id,
                position=0,
                kind="iva",
                rate=inv.vat_rate,
                base=inv.subtotal,
                amount=inv.vat,
            )
        )
    if inv.irpf_rate:
        s.add(
            InvoiceTax(
                organization_id=org_id,
                invoice_id=invoice_id,
                position=1,
                kind="irpf",
                rate=inv.irpf_rate,
                base=inv.subtotal,
                amount=inv.irpf,
            )
        )


# ---------------------------------------------------------------------------------
# Caducidad
# ---------------------------------------------------------------------------------
async def _delete_demo_user(
    db: Database, storage: StorageClient | None, user_id: uuid.UUID
) -> None:
    async with db.admin_session() as s:
        result = await s.execute(
            text("select * from private.delete_user_account(:u)"), {"u": user_id}
        )
        deleted = [row[0] for row in result.all()]
        await s.commit()
    await purge_organization_files(storage, deleted)


async def purge_expired_demos(db: Database, storage: StorageClient | None, limit: int = 50) -> int:
    """Borra las cuentas demo caducadas (datos, archivos y usuario). Devuelve cuántas."""
    async with db.admin_session() as s:
        users = (
            (
                await s.execute(
                    text(
                        "select m.user_id from organizations o "
                        "join organization_members m on m.organization_id = o.id "
                        "where o.is_demo and o.demo_expires_at < now() limit :n"
                    ),
                    {"n": limit},
                )
            )
            .scalars()
            .all()
        )
        await s.execute(
            text("delete from demo_signups where created_at < now() - interval '48 hours'")
        )
        await s.commit()
    for user_id in users:
        try:
            await _delete_demo_user(db, storage, user_id)
        except Exception:
            logger.exception("No se pudo borrar una demo caducada")
    if users:
        logger.info("Demos caducadas borradas", extra={"count": len(users)})
    return len(users)
