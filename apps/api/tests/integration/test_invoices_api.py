"""Revisión y confirmación de facturas a través de la API real."""

import uuid
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import Database
from app.storage.client import StorageClient
from tests.integration.conftest import SbUser
from tests.integration.test_documents_api import upload
from tests.integration.test_processing import FakeOcr, invoice_pdf, processor

MakeUser = Callable[..., SbUser]


async def processed_invoice(
    api: TestClient, db: Database, storage: StorageClient, user: SbUser, data: bytes | None = None
) -> dict[str, Any]:
    """Sube la factura de ejemplo, la procesa y devuelve su detalle."""
    doc_id = upload(api, user, data or invoice_pdf(), "factura.pdf").json()["id"]
    await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))
    items = api.get("/v1/documents", headers=user.headers).json()["items"]
    invoice_id = next(i["invoice_id"] for i in items if i["id"] == doc_id)
    r = api.get(f"/v1/invoices/{invoice_id}", headers=user.headers)
    assert r.status_code == 200
    detail: dict[str, Any] = r.json()
    return detail


def draft_from(detail: dict[str, Any], **changes: Any) -> dict[str, Any]:
    fields = {k: v for k, v in detail["fields"].items()}
    fields.update(changes)
    fields["expected_updated_at"] = detail["updated_at"]
    return fields


def complete_taxes(detail: dict[str, Any]) -> list[dict[str, Any]]:
    """La factura de ejemplo no imprime la base de la línea de IVA: se completa a mano."""
    return [{**t, "base": t["base"] or "100,00"} for t in detail["fields"]["taxes"]]


async def test_detail_includes_extraction_evidence_and_alerts(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    detail = await processed_invoice(api, db, storage, user)

    assert detail["status"] == "needs_review"
    assert detail["can_edit"] is True
    assert detail["fields"]["total"] == "121.00"
    assert detail["fields"]["taxes"] == [
        {"kind": "iva", "rate": "21.00", "base": None, "amount": "21.00"}
    ]
    assert detail["document"]["page_count"] == 1
    extraction = detail["extraction"]
    assert extraction["provider"] == "rules"
    assert extraction["text_source"] == "pdf_text"
    assert extraction["evidence"]["total"] == {"page": 1, "text": "TOTAL 121,00 €"}
    # La línea de IVA sin base impide confirmar y sugiere la base imponible.
    incomplete = next(a for a in detail["alerts"] if a["code"] == "incomplete_tax_line")
    assert incomplete["severity"] == "error"
    assert incomplete["details"]["suggested_base"] == "100.00"

    # El worker también guardó las alertas abiertas.
    async with db.admin_session() as s:
        stored = (
            (
                await s.execute(
                    text(
                        "select code from validation_alerts "
                        "where invoice_id = :i and resolved_at is null"
                    ),
                    {"i": detail["id"]},
                )
            )
            .scalars()
            .all()
        )
    assert "incomplete_tax_line" in stored


async def test_page_images(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    owner, other = make_user(), make_user()
    detail = await processed_invoice(api, db, storage, owner)
    doc_id = detail["document"]["id"]

    r = api.get(f"/v1/documents/{doc_id}/pages/1", headers=owner.headers)
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "private, max-age=600"
    assert r.content.startswith(b"\xff\xd8")
    zoomed = api.get(f"/v1/documents/{doc_id}/pages/1?zoom=2", headers=owner.headers)
    assert len(zoomed.content) > len(r.content)
    rotated = api.get(f"/v1/documents/{doc_id}/pages/1?rotate=90", headers=owner.headers)
    assert rotated.status_code == 200 and rotated.content != r.content
    assert (
        api.get(f"/v1/documents/{doc_id}/pages/1?rotate=45", headers=owner.headers).status_code
        == 422
    )

    assert api.get(f"/v1/documents/{doc_id}/pages/2", headers=owner.headers).status_code == 404
    assert (
        api.get(f"/v1/documents/{doc_id}/pages/1?zoom=3", headers=owner.headers).status_code == 422
    )
    # Otra cuenta no puede ver la página, aunque ya esté en la caché del servidor.
    assert api.get(f"/v1/documents/{doc_id}/pages/1", headers=other.headers).status_code == 404


async def test_save_draft_parses_spanish_amounts_and_detects_conflicts(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    detail = await processed_invoice(api, db, storage, user)
    url = f"/v1/invoices/{detail['id']}"

    r = api.put(
        url,
        headers=user.headers,
        json=draft_from(
            detail, subtotal="1.000,00", total="1.210,00", supplier_tax_id="b-40254252"
        ),
    )
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["fields"]["subtotal"] == "1000.00"
    assert saved["fields"]["supplier_tax_id"] == "B40254252"
    assert saved["updated_at"] != detail["updated_at"]
    assert "totals_mismatch" in {a["code"] for a in saved["alerts"]}

    # Guardar con la versión antigua: otra pestaña ya la había cambiado.
    stale = api.put(url, headers=user.headers, json=draft_from(detail))
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "invoice_modified"

    bad = api.put(url, headers=user.headers, json=draft_from(saved, total="12,345"))
    assert bad.status_code == 422
    assert bad.json()["error"]["details"] == [
        {"field": "body.total", "type": "value_error", "message": "Como máximo dos decimales."}
    ]


async def test_check_does_not_save(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    detail = await processed_invoice(api, db, storage, user)
    r = api.post(
        f"/v1/invoices/{detail['id']}/check",
        headers=user.headers,
        json=draft_from(detail, total="200,00", taxes=complete_taxes(detail)),
    )
    assert r.status_code == 200
    mismatch = next(a for a in r.json()["alerts"] if a["code"] == "totals_mismatch")
    assert mismatch["details"] == {"expected": "121.00", "actual": "200.00"}
    again = api.get(f"/v1/invoices/{detail['id']}", headers=user.headers).json()
    assert again["fields"]["total"] == "121.00"
    assert again["updated_at"] == detail["updated_at"]


async def test_validate_links_supplier_and_locks_the_invoice(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    detail = await processed_invoice(api, db, storage, user)
    url = f"/v1/invoices/{detail['id']}"

    # Con errores (base de IVA vacía) no se confirma.
    r = api.post(f"{url}/validate", headers=user.headers, json=draft_from(detail))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invoice_has_errors"
    assert [d["code"] for d in r.json()["error"]["details"]] == ["incomplete_tax_line"]

    categories = api.get("/v1/categories", headers=user.headers).json()
    assert categories and all(c["is_system"] for c in categories)
    category_id = categories[0]["id"]

    body = draft_from(detail, taxes=complete_taxes(detail), category_id=category_id, total="121,00")
    r = api.post(f"{url}/validate", headers=user.headers, json=body)
    assert r.status_code == 200, r.text
    validated = r.json()
    assert validated["status"] == "validated"
    assert validated["validated_at"] is not None
    assert validated["can_edit"] is False
    assert validated["supplier_id"] is not None
    assert validated["fields"]["taxes"][0]["base"] == "100.00"

    async with db.admin_session() as s:
        supplier = (
            await s.execute(
                text("select name, tax_id, default_category_id from suppliers where id = :i"),
                {"i": validated["supplier_id"]},
            )
        ).one()
        audit = (
            await s.execute(
                text(
                    "select changes from audit_logs where entity_id = :i "
                    "and action = 'invoice.validated'"
                ),
                {"i": detail["id"]},
            )
        ).scalar_one()
    assert supplier.name == "Papelería Ejemplo Norte S.L."
    assert supplier.tax_id == "B40254252"
    assert str(supplier.default_category_id) == category_id
    # La auditoría guarda nombres de campo, nunca valores.
    # Solo se completó la base de la línea de IVA.
    assert audit == {"edited_fields": ["taxes"], "acknowledged_warnings": []}

    # Confirmada: no se edita sin reabrirla.
    locked = api.put(url, headers=user.headers, json=draft_from(validated))
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "invoice_not_editable"
    reopened = api.post(
        f"{url}/reopen", headers=user.headers, json={"expected_updated_at": validated["updated_at"]}
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "needs_review"
    assert reopened.json()["validated_at"] is None


async def test_duplicate_and_iban_change_need_acknowledgement(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    first = await processed_invoice(api, db, storage, user)
    body = draft_from(first, taxes=complete_taxes(first), supplier_iban="ES3755681518844729405576")
    assert (
        api.post(
            f"/v1/invoices/{first['id']}/validate", headers=user.headers, json=body
        ).status_code
        == 200
    )

    # Misma factura otra vez (p. ej. reenviada por correo) con otro IBAN.
    second = await processed_invoice(api, db, storage, user)
    body = draft_from(
        second, taxes=complete_taxes(second), supplier_iban="ES2152477647258771884133"
    )
    r = api.post(f"/v1/invoices/{second['id']}/validate", headers=user.headers, json=body)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "warnings_not_acknowledged"
    assert {d["code"] for d in r.json()["error"]["details"]} == {
        "possible_duplicate",
        "iban_changed",
    }

    r = api.post(
        f"/v1/invoices/{second['id']}/validate",
        headers=user.headers,
        json={**body, "acknowledge_warnings": True},
    )
    assert r.status_code == 200, r.text
    async with db.admin_session() as s:
        rows = (
            await s.execute(
                text(
                    "select code, resolved_at is not null as resolved, resolved_by "
                    "from validation_alerts "
                    "where invoice_id = :i order by code"
                ),
                {"i": second["id"]},
            )
        ).all()
        known_iban = (
            await s.execute(
                text("select iban from suppliers where id = :i"), {"i": r.json()["supplier_id"]}
            )
        ).scalar_one()
    assert {row.code for row in rows} == {"iban_changed", "possible_duplicate"}
    assert all(row.resolved and str(row.resolved_by) == user.id for row in rows)
    # El IBAN conocido del proveedor no se sobrescribe con el de una factura.
    assert known_iban == "ES3755681518844729405576"


async def test_isolation_and_categories(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    owner, other = make_user(), make_user()
    detail = await processed_invoice(api, db, storage, owner)
    url = f"/v1/invoices/{detail['id']}"

    assert api.get(url, headers=other.headers).status_code == 404
    assert api.put(url, headers=other.headers, json=draft_from(detail)).status_code == 404
    assert (
        api.post(f"{url}/validate", headers=other.headers, json=draft_from(detail)).status_code
        == 404
    )

    # Una categoría de otra organización no se puede asignar.
    async with db.admin_session() as s:
        org = (
            await s.execute(
                text("select default_organization_id from profiles where id = :u"), {"u": other.id}
            )
        ).scalar_one()
        foreign = (
            await s.execute(
                text(
                    "insert into categories (organization_id, name, slug) "
                    "values (:o, 'Ajena', 'ajena') returning id"
                ),
                {"o": org},
            )
        ).scalar_one()
        await s.commit()
    r = api.put(url, headers=owner.headers, json=draft_from(detail, category_id=str(foreign)))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_category"


async def test_failed_document_can_be_filled_by_hand(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    from tests.factories import make_image

    user = make_user()
    doc_id = upload(api, user, make_image("PNG", (300, 200)), "foto.png", "image/png").json()["id"]
    await processor(db, storage, FakeOcr([])).run_once(uuid.UUID(doc_id))
    item = next(
        i
        for i in api.get("/v1/documents", headers=user.headers).json()["items"]
        if i["id"] == doc_id
    )
    detail = api.get(f"/v1/invoices/{item['invoice_id']}", headers=user.headers).json()
    assert detail["status"] == "failed"
    assert detail["can_edit"] is True
    assert detail["processing_error"] == "No se ha encontrado texto legible en la imagen."
    assert detail["extraction"] is None

    r = api.put(
        f"/v1/invoices/{detail['id']}",
        headers=user.headers,
        json=draft_from(detail, supplier_name="Bar Ejemplo", total="8,50", issue_date="2026-12-01"),
    )
    assert r.status_code == 200
    assert r.json()["status"] == "needs_review"


async def test_counts(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    assert api.get("/v1/invoices/counts", headers=user.headers).json() == {
        "pending_processing": 0,
        "processing": 0,
        "failed": 0,
        "needs_review": 0,
        "validated": 0,
        "next_review_id": None,
    }
    detail = await processed_invoice(api, db, storage, user)
    counts = api.get("/v1/invoices/counts", headers=user.headers).json()
    assert counts["needs_review"] == 1
    assert counts["next_review_id"] == detail["id"]
