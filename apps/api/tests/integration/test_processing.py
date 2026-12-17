"""Procesamiento con la cola real: subida → worker → factura pendiente de revisión."""

import uuid
from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from app.db.session import Database
from app.services.processing import Processor
from app.storage.client import StorageClient, storage_from_settings
from tests.factories import make_image
from tests.integration.conftest import SbUser, integration_settings
from tests.integration.test_documents_api import upload

MakeUser = Callable[..., SbUser]
DATASET = Path(__file__).resolve().parents[4] / "datasets" / "invoices"


class FakeOcr:
    def __init__(self, lines: list[str]) -> None:
        self.lines = lines

    def recognize(self, image: Image.Image) -> list[str]:
        return self.lines


class BrokenStorage:
    """Storage que falla al descargar: simula una caída temporal."""

    async def download(self, path: str) -> bytes:
        raise ConnectionError("Storage caído")


def invoice_pdf() -> bytes:
    document = pymupdf.open()  # type: ignore[no-untyped-call]
    page = document.new_page()
    font = pymupdf.Font("helv")  # type: ignore[no-untyped-call]
    writer = pymupdf.TextWriter(page.rect)  # type: ignore[no-untyped-call]
    lines = [
        "Papelería Ejemplo Norte S.L.",
        "CIF: B40254252",
        "Nº factura: 2026-0042",
        "Fecha: 15/09/2026",
        "Base imponible   100,00 €",
        "IVA 21%   21,00 €",
        "TOTAL   121,00 €",
    ]
    for i, line in enumerate(lines):
        writer.append((72, 72 + i * 18), line, font=font, fontsize=11)  # type: ignore[no-untyped-call]
    writer.write_text(page)  # type: ignore[no-untyped-call]
    data: bytes = document.tobytes()  # type: ignore[no-untyped-call]
    return data


@pytest.fixture
async def storage() -> AsyncIterator[StorageClient]:
    client = storage_from_settings(integration_settings())
    assert client is not None
    yield client
    await client.aclose()


def processor(db: Database, storage: object, ocr: object) -> Processor:
    return Processor(db, storage, integration_settings(), ocr, "test-worker")  # type: ignore[arg-type]


async def job_rows(db: Database, document_id: str) -> list[dict[str, object]]:
    async with db.admin_session() as s:
        rows = await s.execute(
            text(
                "select status, attempt, error_code, error_message, run_after > now() as delayed "
                "from processing_jobs where document_id = :d order by created_at"
            ),
            {"d": document_id},
        )
        return [dict(r._mapping) for r in rows]


def listed(api: TestClient, user: SbUser, document_id: str) -> dict[str, object]:
    items = api.get("/v1/documents", headers=user.headers).json()["items"]
    item: dict[str, object] = next(i for i in items if i["id"] == document_id)
    return item


async def test_upload_is_processed_into_a_draft(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    doc_id = upload(api, user, invoice_pdf(), "factura.pdf").json()["id"]
    assert listed(api, user, doc_id)["status"] == "pending_processing"

    assert await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))

    item = listed(api, user, doc_id)
    assert item["status"] == "needs_review"
    assert item["summary"] == {
        "supplier_name": "Papelería Ejemplo Norte S.L.",
        "invoice_number": "2026-0042",
        "issue_date": "2026-09-15",
        "total": "121.00",
        "currency": "EUR",
    }
    assert item["error_message"] is None
    jobs = await job_rows(db, doc_id)
    assert [(j["status"], j["attempt"]) for j in jobs] == [("succeeded", 1)]

    async with db.admin_session() as s:
        result = (
            await s.execute(
                text(
                    "select provider, text_source, data, evidence from extraction_results "
                    "where document_id = :d"
                ),
                {"d": doc_id},
            )
        ).one()
        invoice = (
            await s.execute(
                text(
                    "select subtotal, tax_total, supplier_tax_id from invoices "
                    "where document_id = :d"
                ),
                {"d": doc_id},
            )
        ).one()
        actions = (
            await s.execute(
                text(
                    "select action, actor_id from audit_logs "
                    "where entity_id = :d order by created_at"
                ),
                {"d": doc_id},
            )
        ).all()
    assert result.provider == "rules"
    assert result.text_source == "pdf_text"
    assert result.data["total"] == "121.00"  # Decimal serializado como texto, nunca float
    assert result.evidence["total"] == {"page": 1, "text": "TOTAL 121,00 €"}
    assert str(invoice.subtotal) == "100.00"
    assert invoice.supplier_tax_id == "B40254252"
    assert [a.action for a in actions] == ["document.uploaded", "document.processed"]
    assert actions[1].actor_id is None  # acción del sistema


async def test_unreadable_document_fails_without_retry(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    doc_id = upload(api, user, make_image("PNG", (300, 200)), "foto.png", "image/png").json()["id"]

    assert await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))

    item = listed(api, user, doc_id)
    assert item["status"] == "failed"
    assert item["summary"] is None
    assert item["error_message"] == "No se ha encontrado texto legible en la imagen."
    jobs = await job_rows(db, doc_id)
    assert [(j["status"], j["error_code"]) for j in jobs] == [("failed", "no_text")]


async def test_temporary_error_is_retried_later(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    doc_id = upload(api, user, invoice_pdf(), "factura.pdf").json()["id"]

    assert await processor(db, BrokenStorage(), FakeOcr([])).run_once(uuid.UUID(doc_id))

    jobs = await job_rows(db, doc_id)
    assert len(jobs) == 1
    assert jobs[0]["status"] == "queued"
    assert jobs[0]["attempt"] == 1
    assert jobs[0]["error_code"] == "processing_error"
    assert jobs[0]["delayed"] is True  # espera antes del siguiente intento
    assert listed(api, user, doc_id)["status"] == "pending_processing"
    # Mientras espera, no se puede volver a reservar.
    assert not await processor(db, BrokenStorage(), FakeOcr([])).run_once(uuid.UUID(doc_id))


async def test_reprocess_after_failure(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    doc_id = upload(api, user, make_image("PNG", (300, 200)), "foto.png", "image/png").json()["id"]
    path = f"/v1/documents/{doc_id}/reprocess"

    # Con un trabajo en cola no se puede encolar otro.
    r = api.post(path, headers=user.headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "document_already_processing"

    await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))
    r = api.post(path, headers=user.headers)
    assert r.status_code == 202
    assert r.json()["status"] == "pending_processing"

    ocr = FakeOcr(["Ticket Ejemplo S.L.", "TOTAL 8,50 €"])
    await processor(db, storage, ocr).run_once(uuid.UUID(doc_id))
    item = listed(api, user, doc_id)
    assert item["status"] == "needs_review"
    assert item["summary"]["total"] == "8.50"  # type: ignore[index]
    jobs = await job_rows(db, doc_id)
    assert [j["status"] for j in jobs] == ["failed", "succeeded"]


async def test_reprocess_rules(api: TestClient, db: Database, make_user: MakeUser) -> None:
    owner, other = make_user(), make_user()
    doc_id = upload(api, owner, invoice_pdf(), "factura.pdf").json()["id"]

    # Otra cuenta no ve el documento.
    assert api.post(f"/v1/documents/{doc_id}/reprocess", headers=other.headers).status_code == 404

    # Una factura confirmada nunca se vuelve a procesar.
    async with db.admin_session() as s:
        await s.execute(
            text("update processing_jobs set status = 'succeeded' where document_id = :d"),
            {"d": doc_id},
        )
        await s.execute(
            text(
                "update invoices set status = 'validated', validated_at = now() "
                "where document_id = :d"
            ),
            {"d": doc_id},
        )
        await s.commit()
    r = api.post(f"/v1/documents/{doc_id}/reprocess", headers=owner.headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "document_not_reprocessable"


async def test_validated_invoice_is_never_overwritten(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    """Si alguien confirma la factura mientras el trabajo está en cola, el worker no la toca."""
    user = make_user()
    doc_id = upload(api, user, invoice_pdf(), "factura.pdf").json()["id"]
    async with db.admin_session() as s:
        await s.execute(
            text(
                "update invoices set status = 'validated', validated_at = now(), total = 999.99, "
                "supplier_name = 'Revisado' "
                "where document_id = :d"
            ),
            {"d": doc_id},
        )
        await s.commit()

    await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))

    async with db.admin_session() as s:
        row = (
            await s.execute(
                text("select status, total, supplier_name from invoices where document_id = :d"),
                {"d": doc_id},
            )
        ).one()
    assert (row.status, str(row.total), row.supplier_name) == ("validated", "999.99", "Revisado")


async def test_stale_running_job_is_requeued(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    doc_id = upload(api, user, invoice_pdf(), "factura.pdf").json()["id"]
    worker = processor(db, storage, FakeOcr([]))
    job = await worker.claim(uuid.UUID(doc_id))
    assert job is not None
    assert listed(api, user, doc_id)["status"] == "processing"
    # El worker "muere" sin terminar: su reserva envejece.
    async with db.admin_session() as s:
        await s.execute(
            text("update processing_jobs set locked_at = now() - interval '1 hour' where id = :j"),
            {"j": job.id},
        )
        await s.commit()

    assert await worker.reap_stale() >= 1

    assert (await job_rows(db, doc_id))[0]["status"] == "queued"
    assert listed(api, user, doc_id)["status"] == "pending_processing"


@pytest.mark.skipif(not DATASET.is_dir(), reason="dataset no disponible")
async def test_dataset_invoice_end_to_end(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    data = (DATASET / "009-tabla.pdf").read_bytes()
    doc_id = upload(api, user, data, "009-tabla.pdf").json()["id"]
    await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))
    async with db.admin_session() as s:
        taxes = (
            await s.execute(
                text(
                    "select t.rate, t.base, t.amount from invoice_taxes t "
                    "join invoices i on i.id = t.invoice_id "
                    "where i.document_id = :d order by t.rate"
                ),
                {"d": doc_id},
            )
        ).all()
    # Tabla de impuestos con dos tipos: base y cuota de cada uno.
    assert [(str(r.rate), str(r.base), str(r.amount)) for r in taxes] == [
        ("10.00", "8.25", "0.83"),
        ("21.00", "2409.50", "506.00"),
    ]
