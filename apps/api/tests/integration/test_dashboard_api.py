"""Dashboard: indicadores y series calculados en PostgreSQL, a través de la API real."""

import uuid
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient

from app.db.models import InvoiceTax
from app.db.session import Database
from app.domain.dates import local_today
from app.services.invoices import SCALAR_FIELDS
from app.storage.client import StorageClient
from tests.integration.conftest import SbUser
from tests.integration.test_invoices_api import complete_taxes, draft_from, processed_invoice
from tests.integration.test_management_api import org_of, seed, seed_supplier

MakeUser = Callable[..., SbUser]
TODAY = local_today()
THIS_MONTH = TODAY.replace(day=1)
PREVIOUS_MONTH = (THIS_MONTH - timedelta(days=1)).replace(day=1)


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def dashboard(api: TestClient, user: SbUser, **params: Any) -> dict[str, Any]:
    r = api.get("/v1/dashboard", headers=user.headers, params=params)
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


async def add_tax(db: Database, user: SbUser, invoice_id: str, kind: str, amount: str) -> None:
    org = await org_of(db, user)
    async with db.admin_session() as s:
        s.add(
            InvoiceTax(
                organization_id=org,
                invoice_id=uuid.UUID(invoice_id),
                kind=kind,
                rate=Decimal("21.00"),
                base=Decimal("100.00"),
                amount=Decimal(amount),
            )
        )
        await s.commit()


async def test_empty_dashboard_has_default_period_and_zeros(
    api: TestClient, make_user: MakeUser
) -> None:
    user = make_user()
    body = dashboard(api, user)
    assert body["total_invoices"] == 0
    assert body["kpis"]["spend"] == "0.00"
    assert body["kpis"]["time_saved"]["minutes"] == 0
    # Últimos 12 meses, incluido el actual, sin huecos.
    assert len(body["monthly"]) == 12
    assert body["monthly"][-1] == {"month": month_key(TODAY), "total": "0.00", "count": 0}
    assert body["period"]["date_from"] == f"{body['monthly'][0]['month']}-01"
    assert body["by_category"] == [] and body["by_supplier"] == [] and body["upcoming"] == []
    assert {s["status"]: s["count"] for s in body["statuses"]}["validated"] == 0


async def test_kpis_charts_and_filters(api: TestClient, db: Database, make_user: MakeUser) -> None:
    user, other = make_user(), make_user()
    category = api.get("/v1/categories", headers=user.headers).json()[0]
    s1 = await seed_supplier(db, user, name="Papelería Uno")
    s2 = await seed_supplier(db, user, name="Gestoría Dos")

    this_month = await seed(
        db,
        user,
        supplier_id=uuid.UUID(s1),
        supplier_name="Papelería Uno",
        category_id=uuid.UUID(category["id"]),
        issue_date=TODAY,
        due_date=TODAY - timedelta(days=2),  # sin pagar y vencida
        total=Decimal("121.00"),
    )
    await add_tax(db, user, this_month, "iva", "21.00")
    previous = await seed(
        db,
        user,
        supplier_id=uuid.UUID(s2),
        supplier_name="Gestoría Dos",
        issue_date=PREVIOUS_MONTH,
        total=Decimal("200.00"),
        payment_status="paid",
        paid_at=PREVIOUS_MONTH,
    )
    await add_tax(db, user, previous, "igic", "14.00")
    # En dólares: cuenta como confirmada, pero no se suma a ningún importe.
    await seed(db, user, issue_date=TODAY, total=Decimal("999.00"), currency="USD")
    # Sin revisar y sin fecha: cuenta por la fecha de subida, no suma gasto.
    await seed(db, user, status="needs_review", total=Decimal("50.00"))
    # Fuera del periodo por defecto.
    await seed(db, user, issue_date=TODAY - timedelta(days=800), total=Decimal("7.00"))
    # De otra cuenta: nunca aparece.
    await seed(db, other, issue_date=TODAY, total=Decimal("5000.00"))

    body = dashboard(api, user)
    k = body["kpis"]
    assert k["spend"] == "321.00"
    assert k["month"] == {
        "month": month_key(THIS_MONTH),
        "total": "121.00",
        "previous_month": month_key(PREVIOUS_MONTH),
        "previous_total": "200.00",
    }
    assert (k["processed"], k["pending_review"], k["validated"]) == (4, 1, 3)
    assert k["overdue"] == {"count": 1, "amount": "121.00"}
    assert k["paid"] == {"count": 1, "amount": "200.00"}
    assert k["pending_payment"] == {"count": 1, "amount": "0.00"}  # la de USD, sin importe
    assert (k["vat"], k["igic"]) == ("21.00", "14.00")
    assert (k["suppliers_active"], k["suppliers_total"]) == (2, 2)
    assert body["other_currencies"] == 1
    assert body["total_invoices"] == 4

    months = {m["month"]: m for m in body["monthly"]}
    assert months[month_key(THIS_MONTH)]["total"] == "121.00"
    assert months[month_key(PREVIOUS_MONTH)]["total"] == "200.00"
    assert sum(Decimal(m["total"]) for m in body["monthly"]) == Decimal("321.00")

    assert [(c["name"], c["total"]) for c in body["by_category"]] == [
        ("Sin categoría", "200.00"),
        (category["name"], "121.00"),
    ]
    assert body["by_category"][1]["color"] == category["color"]
    assert [(s["name"], s["total"]) for s in body["by_supplier"]] == [
        ("Gestoría Dos", "200.00"),
        ("Papelería Uno", "121.00"),
    ]
    comparison = body["comparison"]
    assert comparison["month"] == month_key(THIS_MONTH)
    assert (comparison["current_total"], comparison["previous_total"]) == ("121.00", "200.00")

    statuses = {s["status"]: s["count"] for s in body["statuses"]}
    assert statuses == {
        "pending_processing": 0,
        "processing": 0,
        "failed": 0,
        "needs_review": 1,
        "validated": 3,
    }
    assert [(u["id"], u["overdue"]) for u in body["upcoming"]] == [(this_month, True)]

    # Filtros.
    assert dashboard(api, user, supplier_id=s1)["kpis"]["spend"] == "121.00"
    assert dashboard(api, user, category="none")["kpis"]["spend"] == "200.00"
    only_review = dashboard(api, user, status=["needs_review"])
    assert only_review["kpis"]["spend"] == "0.00"
    assert only_review["kpis"]["pending_review"] == 1
    wide = dashboard(api, user, date_from=str(TODAY - timedelta(days=900)), date_to=str(TODAY))
    assert wide["kpis"]["spend"] == "328.00"


async def test_invalid_parameters(api: TestClient, make_user: MakeUser) -> None:
    user = make_user()
    r = api.get(
        "/v1/dashboard",
        headers=user.headers,
        params={"date_from": "2026-05-01", "date_to": "2026-01-01"},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_period"
    r = api.get(
        "/v1/dashboard",
        headers=user.headers,
        params={"date_from": "2010-01-01", "date_to": "2026-01-01"},
    )
    assert r.json()["error"]["code"] == "invalid_period"
    for params in ({"category": "x"}, {"status": "inventado"}, {"date_from": "ayer"}):
        assert api.get("/v1/dashboard", headers=user.headers, params=params).status_code == 422
    assert api.get("/v1/dashboard").status_code == 401


async def test_time_saved_counts_fields_kept_after_review(
    api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    detail = await processed_invoice(api, db, storage, user)
    read = {
        name
        for name, value in detail["extraction"]["values"].items()
        if name in SCALAR_FIELDS and value is not None
    }
    assert "invoice_number" in read
    # Se corrige el número de factura: ese dato no cuenta como ahorro.
    body = draft_from(detail, taxes=complete_taxes(detail), invoice_number="CORREGIDO-1")
    r = api.post(f"/v1/invoices/{detail['id']}/validate", headers=user.headers, json=body)
    assert r.status_code == 200, r.text

    issue = date.fromisoformat(r.json()["fields"]["issue_date"])
    saved = dashboard(
        api, user, date_from=str(issue.replace(day=1)), date_to=str(issue.replace(day=28))
    )["kpis"]["time_saved"]
    assert saved["invoices"] == 1
    assert saved["fields_kept"] == len(read) - 1
    assert saved["seconds_per_field"] == 8
    assert saved["minutes"] == round((len(read) - 1) * 8 / 60)
