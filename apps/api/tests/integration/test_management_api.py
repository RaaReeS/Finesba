"""Gestión de facturas, proveedores y categorías a través de la API real."""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.db.models import Invoice, Supplier
from app.db.session import Database
from app.domain.dates import local_today
from tests.integration.conftest import SbUser

MakeUser = Callable[..., SbUser]
TODAY = local_today()


async def org_of(db: Database, user: SbUser) -> uuid.UUID:
    async with db.admin_session() as s:
        org: uuid.UUID = (
            await s.execute(
                text("select default_organization_id from profiles where id = :u"),
                {"u": user.uuid},
            )
        ).scalar_one()
    return org


async def seed(db: Database, user: SbUser, **fields: Any) -> str:
    """Crea una factura directamente en la base de datos (sin documento)."""
    org = await org_of(db, user)
    values: dict[str, Any] = {"status": "validated", "currency": "EUR", **fields}
    if values["status"] == "validated":
        values.setdefault("validated_at", datetime.now(UTC))
    async with db.admin_session() as s:
        invoice = Invoice(organization_id=org, **values)
        s.add(invoice)
        await s.commit()
        return str(invoice.id)


async def seed_supplier(db: Database, user: SbUser, **fields: Any) -> str:
    org = await org_of(db, user)
    async with db.admin_session() as s:
        supplier = Supplier(organization_id=org, **fields)
        s.add(supplier)
        await s.commit()
        return str(supplier.id)


def ids(page: dict[str, Any]) -> list[str]:
    return [item["id"] for item in page["items"]]


def listing(api: TestClient, user: SbUser, **params: Any) -> dict[str, Any]:
    r = api.get("/v1/invoices", headers=user.headers, params=params)
    assert r.status_code == 200, r.text
    page: dict[str, Any] = r.json()
    return page


def detail(api: TestClient, user: SbUser, invoice_id: str) -> dict[str, Any]:
    r = api.get(f"/v1/invoices/{invoice_id}", headers=user.headers)
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


# -- listado -------------------------------------------------------------------------
async def test_list_search_filters_sort_and_pagination(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user, other = make_user(), make_user()
    paper = await seed(
        db,
        user,
        supplier_name="Papelería Ejemplo S.L.",
        supplier_tax_id="B12345678",
        invoice_number="2026-0147",
        issue_date=date(2026, 11, 3),
        total=Decimal("145.20"),
        tags=["oficina"],
    )
    overdue = await seed(
        db,
        user,
        supplier_name="Gestoría Norte",
        invoice_number="GN-9",
        issue_date=date(2026, 10, 1),
        due_date=TODAY - timedelta(days=3),
        total=Decimal("1210.00"),
    )
    paid = await seed(
        db,
        user,
        supplier_name="Luz y Gas SA",
        issue_date=date(2026, 9, 15),
        total=Decimal("88.40"),
        payment_status="paid",
        paid_at=date(2026, 9, 20),
    )
    draft = await seed(db, user, status="needs_review", supplier_name="Borrador Uno")
    await seed(db, other, supplier_name="Papelería de otra cuenta", total=Decimal("1"))

    everything = listing(api, user)
    assert everything["total"] == 4
    assert ids(everything)[0] == draft  # por defecto, lo último subido primero

    assert ids(listing(api, user, q="papeler")) == [paper]
    assert ids(listing(api, user, q="0147")) == [paper]
    assert ids(listing(api, user, q="b1234")) == [paper]
    assert ids(listing(api, user, q="100%_")) == []  # comodines escapados
    assert set(ids(listing(api, user, status=["needs_review"]))) == {draft}
    assert ids(listing(api, user, payment="overdue")) == [overdue]
    assert ids(listing(api, user, payment="paid")) == [paid]
    assert ids(listing(api, user, tag="oficina")) == [paper]
    assert set(ids(listing(api, user, date_from="2026-10-01", date_to="2026-11-30"))) == {
        paper,
        overdue,
    }
    assert ids(listing(api, user, min_total="1.000,00")) == [overdue]
    assert set(ids(listing(api, user, max_total="145,20"))) == {paper, paid}
    assert len(listing(api, user, category="none")["items"]) == 4

    # Orden por total: los que no tienen total, al final en ambos sentidos.
    assert ids(listing(api, user, sort="total", order="asc")) == [paid, paper, overdue, draft]
    assert ids(listing(api, user, sort="total", order="desc")) == [overdue, paper, paid, draft]
    assert ids(listing(api, user, sort="supplier", order="asc"))[0] == draft

    page = listing(api, user, sort="total", order="asc", limit=2, offset=2)
    assert page["total"] == 4 and ids(page) == [overdue, draft]

    item = next(i for i in everything["items"] if i["id"] == overdue)
    assert item["payment_status"] == "overdue"
    assert item["total"] == "1210.00"
    assert item["open_alerts"] == 0
    # Facturas sembradas sin documento: no hay original que abrir ni borrar.
    assert item["document_id"] is None and item["document_filename"] is None


async def test_list_rejects_invalid_parameters(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    for params in (
        {"min_total": "1,234"},  # ambiguo
        {"limit": "101"},
        {"category": "no-es-un-id"},
        {"sort": "drop table"},
        {"status": "inventado"},
    ):
        r = api.get("/v1/invoices", headers=user.headers, params=params)
        assert r.status_code == 422, params
    assert api.get("/v1/invoices").status_code == 401


# -- datos de organización ---------------------------------------------------------------
async def test_details_tags_notes_and_payment(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    invoice_id = await seed(db, user, supplier_name="Taller", total=Decimal("50"))
    current = detail(api, user, invoice_id)
    assert current["meta"]["payment_status"] == "pending"

    r = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={
            "expected_updated_at": current["updated_at"],
            "tags": ["Urgente ", "urgente", "Q4  2026"],
            "notes": "Primera línea\r\n  segunda   línea  ",
        },
    )
    assert r.status_code == 200, r.text
    meta = r.json()["meta"]
    assert meta["tags"] == ["urgente", "q4 2026"]
    assert meta["notes"] == "Primera línea\nsegunda línea"

    # Con la versión antigua, conflicto: no se sobrescribe en silencio.
    stale = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={"expected_updated_at": current["updated_at"], "notes": "otra"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "invoice_modified"

    updated_at = r.json()["updated_at"]
    future = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={
            "expected_updated_at": updated_at,
            "payment_status": "paid",
            "paid_at": str(TODAY + timedelta(days=1)),
        },
    )
    assert future.status_code == 422
    assert future.json()["error"]["code"] == "payment_date_in_future"

    paid = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={"expected_updated_at": updated_at, "payment_status": "paid", "paid_at": str(TODAY)},
    )
    assert paid.status_code == 200
    assert paid.json()["meta"]["effective_payment_status"] == "paid"

    pending = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={"expected_updated_at": paid.json()["updated_at"], "payment_status": "pending"},
    )
    assert pending.json()["meta"]["paid_at"] is None

    bad_tag = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={"expected_updated_at": pending.json()["updated_at"], "tags": ["a,b"]},
    )
    assert bad_tag.status_code == 422

    history = api.get(f"/v1/invoices/{invoice_id}/history", headers=user.headers).json()
    assert [h["label"] for h in history] == ["Datos de organización actualizados"] * 3
    assert all(h["actor"] == "you" for h in history)
    assert "Pagada el" in " ".join(history[1]["details"])
    # El historial nunca incluye el contenido de las notas.
    assert "Primera línea" not in str(history)


async def test_payment_requires_a_confirmed_invoice(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    invoice_id = await seed(db, user, status="needs_review", supplier_name="X")
    r = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=user.headers,
        json={
            "expected_updated_at": detail(api, user, invoice_id)["updated_at"],
            "payment_status": "paid",
            "paid_at": str(TODAY),
        },
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invoice_not_validated"


async def test_bulk_actions_and_tags(api: TestClient, db: Database, make_user: MakeUser) -> None:
    user, other = make_user(), make_user()
    a = await seed(db, user, supplier_name="A", tags=["viejo"])
    b = await seed(db, user, supplier_name="B")
    draft = await seed(db, user, status="needs_review", supplier_name="C")
    foreign = await seed(db, other, supplier_name="Ajena")
    category = api.get("/v1/categories", headers=user.headers).json()[0]["id"]

    def bulk(**body: Any) -> dict[str, Any]:
        r = api.post("/v1/invoices/bulk", headers=user.headers, json=body)
        assert r.status_code == 200, r.text
        result: dict[str, Any] = r.json()
        return result

    assert bulk(ids=[a, b, draft, foreign], action="add_tag", tag="Revisado") == {
        "updated": 3,
        "skipped": 1,  # la de la otra cuenta ni se ve
    }
    assert bulk(ids=[a], action="remove_tag", tag="viejo")["updated"] == 1
    assert bulk(ids=[a, b], action="set_category", category_id=category)["updated"] == 2
    assert bulk(ids=[a, b, draft], action="mark_paid", paid_at=str(TODAY)) == {
        "updated": 2,
        "skipped": 1,  # sin confirmar: no se registra el pago
    }

    assert detail(api, user, a)["meta"]["tags"] == ["revisado"]
    assert detail(api, user, b)["fields"]["category_id"] == category
    assert detail(api, user, draft)["meta"]["payment_status"] == "pending"
    assert detail(api, other, foreign)["meta"]["tags"] == []

    tags = api.get("/v1/invoices/tags", headers=user.headers).json()
    assert tags == [{"tag": "revisado", "count": 3}]

    r = api.post("/v1/invoices/bulk", headers=user.headers, json={"ids": [a], "action": "add_tag"})
    assert r.status_code == 422
    r = api.post(
        "/v1/invoices/bulk",
        headers=user.headers,
        json={"ids": [a], "action": "set_category", "category_id": str(uuid.uuid4())},
    )
    assert r.status_code == 422
    history = api.get(f"/v1/invoices/{a}/history", headers=user.headers).json()
    assert {h["details"][0] for h in history} >= {
        "Etiqueta añadida «revisado».",
        "Marcada como pagada.",
    }


async def test_viewer_can_read_but_not_change(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    owner, viewer = make_user(), make_user()
    invoice_id = await seed(db, owner, supplier_name="Compartida")
    org = await org_of(db, owner)
    async with db.admin_session() as s:
        await s.execute(
            text(
                "insert into organization_members (organization_id, user_id, role) "
                "values (:o, :u, 'viewer')"
            ),
            {"o": org, "u": viewer.uuid},
        )
        await s.execute(
            text("update profiles set default_organization_id = :o where id = :u"),
            {"o": org, "u": viewer.uuid},
        )
        await s.commit()

    assert ids(listing(api, viewer)) == [invoice_id]
    current = detail(api, viewer, invoice_id)
    assert current["can_write"] is False
    r = api.patch(
        f"/v1/invoices/{invoice_id}/details",
        headers=viewer.headers,
        json={"expected_updated_at": current["updated_at"], "notes": "x"},
    )
    assert r.status_code == 403
    r = api.post(
        "/v1/invoices/bulk",
        headers=viewer.headers,
        json={"ids": [invoice_id], "action": "add_tag", "tag": "x"},
    )
    assert r.status_code == 403
    assert api.post("/v1/suppliers", headers=viewer.headers, json={"name": "X"}).status_code == 403
    assert api.post("/v1/categories", headers=viewer.headers, json={"name": "X"}).status_code == 403
    assert api.get("/v1/suppliers", headers=viewer.headers).status_code == 200


# -- proveedores --------------------------------------------------------------------------
async def test_supplier_crud_stats_and_isolation(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user, other = make_user(), make_user()
    created = api.post(
        "/v1/suppliers",
        headers=user.headers,
        json={
            "name": "  Papelería   Ejemplo S.L. ",
            "tax_id": "b-1234 5678",
            "iban": "es91 2100 0418 4502 0005 1332",
            "email": "facturas@papeleria.example",
            "notes": "Pedidos los lunes.\nEntrega en 48 h.",
        },
    )
    assert created.status_code == 201, created.text
    supplier = created.json()
    assert supplier["name"] == "Papelería Ejemplo S.L."
    assert supplier["tax_id"] == "B12345678"
    assert supplier["iban"] == "ES9121000418450200051332"
    assert supplier["invoice_count"] == 0 and supplier["total_validated_eur"] is None

    duplicate = api.post(
        "/v1/suppliers", headers=user.headers, json={"name": "Otra", "tax_id": "B12345678"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["details"] == [{"supplier_id": supplier["id"]}]
    for body in (
        {"name": "Mal IBAN", "iban": "ES0000000000000000000000"},
        {"name": "Mal correo", "email": "no-es-correo"},
        {"name": "   "},
    ):
        assert api.post("/v1/suppliers", headers=user.headers, json=body).status_code == 422

    sid = supplier["id"]
    for total, currency, status in (
        ("100.00", "EUR", "validated"),
        ("20.50", "EUR", "validated"),
        ("99.00", "USD", "validated"),
        ("5.00", "EUR", "needs_review"),
    ):
        await seed(
            db,
            user,
            supplier_id=uuid.UUID(sid),
            supplier_name="Papelería Ejemplo S.L.",
            total=Decimal(total),
            currency=currency,
            status=status,
            issue_date=date(2026, 11, 1),
        )
    cheap = await seed_supplier(db, user, name="Bar Esquina")

    page = api.get("/v1/suppliers", headers=user.headers, params={"sort": "spend"}).json()
    assert page["total"] == 2
    first = page["items"][0]
    assert first["id"] == sid
    assert first["invoice_count"] == 4 and first["validated_count"] == 3
    assert first["total_validated_eur"] == "120.50"  # sin sumar dólares
    assert first["has_other_currencies"] is True
    assert first["iban_last4"] == "1332"
    assert page["items"][1]["id"] == cheap
    search = api.get("/v1/suppliers", headers=user.headers, params={"q": "b 1234"}).json()
    assert [i["id"] for i in search["items"]] == [sid]

    current = api.get(f"/v1/suppliers/{sid}", headers=user.headers).json()
    r = api.patch(
        f"/v1/suppliers/{sid}",
        headers=user.headers,
        json={"expected_updated_at": current["updated_at"], "iban": "ES7921000813610123456789"},
    )
    assert r.status_code == 200, r.text
    stale = api.patch(
        f"/v1/suppliers/{sid}",
        headers=user.headers,
        json={"expected_updated_at": current["updated_at"], "phone": "600000000"},
    )
    assert stale.status_code == 409
    async with db.admin_session() as s:
        actions = (
            await s.scalars(
                text("select action from audit_logs where entity_id = :i order by id"),
                {"i": sid},
            )
        ).all()
    assert actions == ["supplier.created", "supplier.iban_changed"]

    assert api.get(f"/v1/suppliers/{sid}", headers=other.headers).status_code == 404
    assert api.get("/v1/suppliers", headers=other.headers).json()["total"] == 0
    assert api.delete(f"/v1/suppliers/{sid}", headers=other.headers).status_code == 404

    assert api.delete(f"/v1/suppliers/{sid}", headers=user.headers).status_code == 204
    # Las facturas se conservan con el nombre impreso, sin vínculo.
    remaining = listing(api, user, q="Papelería")
    assert remaining["total"] == 4
    assert all(i["supplier_id"] is None for i in remaining["items"])


# -- categorías ---------------------------------------------------------------------------
async def test_categories_crud(api: TestClient, db: Database, make_user: MakeUser) -> None:
    user, other = make_user(), make_user()
    system = api.get("/v1/categories", headers=user.headers).json()
    assert system and all(c["is_system"] for c in system)
    system_id = system[0]["id"]

    created = api.post(
        "/v1/categories", headers=user.headers, json={"name": "Cafés y Té", "color": "#AA00ff"}
    )
    assert created.status_code == 201, created.text
    cat = created.json()
    assert cat["is_system"] is False and cat["invoice_count"] == 0

    for name in ("cafés y té", "TECNOLOGÍA"):  # repetida, también con las comunes
        r = api.post("/v1/categories", headers=user.headers, json={"name": name})
        assert r.status_code == 409 and r.json()["error"]["code"] == "category_exists"
    assert (
        api.post(
            "/v1/categories", headers=user.headers, json={"name": "X", "color": "rojo"}
        ).status_code
        == 422
    )
    # El mismo nombre en otra cuenta no choca.
    assert (
        api.post("/v1/categories", headers=other.headers, json={"name": "Cafés y Té"}).status_code
        == 201
    )

    r = api.patch(f"/v1/categories/{system_id}", headers=user.headers, json={"name": "Mía"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "category_is_system"
    assert api.delete(f"/v1/categories/{system_id}", headers=user.headers).status_code == 409
    assert (
        api.patch(
            f"/v1/categories/{cat['id']}", headers=other.headers, json={"name": "Robo"}
        ).status_code
        == 404
    )

    renamed = api.patch(
        f"/v1/categories/{cat['id']}", headers=user.headers, json={"name": "Cafetería"}
    )
    assert renamed.json()["name"] == "Cafetería"

    invoice_id = await seed(db, user, supplier_name="Bar", category_id=uuid.UUID(cat["id"]))
    listed = api.get("/v1/categories", headers=user.headers).json()
    assert next(c for c in listed if c["id"] == cat["id"])["invoice_count"] == 1
    assert ids(listing(api, user, category=cat["id"])) == [invoice_id]

    assert api.delete(f"/v1/categories/{cat['id']}", headers=user.headers).status_code == 204
    assert detail(api, user, invoice_id)["fields"]["category_id"] is None
    async with db.admin_session() as s:
        slugs = (
            await s.scalars(
                select(text("slug"))
                .select_from(text("categories"))
                .where(text("organization_id = :o")),
                {"o": await org_of(db, other)},
            )
        ).all()
    assert slugs == ["cafes-y-te"]
