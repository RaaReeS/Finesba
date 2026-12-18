"""Exportación de facturas a través de la API real: filtros, formatos, auditoría y límites."""

import csv
import io
import json
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import text

from app.db.session import Database
from app.domain.dates import local_today
from app.services import exports
from tests.integration.conftest import SbUser
from tests.integration.test_dashboard_api import add_tax
from tests.integration.test_management_api import org_of, seed, seed_supplier

MakeUser = Callable[..., SbUser]
TODAY = local_today()


def export(api: TestClient, user: SbUser, fmt: str = "json", **params: Any) -> Any:
    r = api.get("/v1/exports/invoices", headers=user.headers, params={"format": fmt, **params})
    assert r.status_code == 200, r.text
    return r


def numbers(api: TestClient, user: SbUser, **params: Any) -> list[str]:
    body = export(api, user, "json", **params).json()
    return [inv["invoice_number"] for inv in body["invoices"]]


async def test_filters_selection_and_isolation(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user, other = make_user(), make_user()
    categories = {
        c["name"]: c["id"] for c in api.get("/v1/categories", headers=user.headers).json()
    }
    tech, office = categories["Tecnología"], categories["Material de oficina"]
    acme = await seed_supplier(db, user, name="Acme S.L.")
    beta = await seed_supplier(db, user, name="Beta S.A.")

    a = await seed(
        db,
        user,
        invoice_number="A",
        issue_date=date(2026, 1, 10),
        supplier_id=acme,
        supplier_name="Acme S.L.",
        category_id=tech,
        total=Decimal("100.00"),
    )
    b = await seed(
        db,
        user,
        invoice_number="B",
        issue_date=date(2026, 2, 10),
        supplier_id=beta,
        supplier_name="Beta S.A.",
        category_id=office,
        total=Decimal("50.00"),
        payment_status="paid",
        paid_at=date(2026, 2, 11),
    )
    await seed(
        db,
        user,
        invoice_number="C",
        issue_date=date(2026, 3, 10),
        supplier_id=acme,
        supplier_name="Acme S.L.",
        total=Decimal("20.00"),
        due_date=TODAY - timedelta(days=3),
    )
    await seed(db, user, invoice_number="D", status="needs_review", issue_date=date(2026, 3, 1))
    await seed(db, user, invoice_number="E", issue_date=None)  # sin fecha de emisión
    await seed(db, other, invoice_number="OTRA", issue_date=date(2026, 1, 15))
    await add_tax(db, user, a, "iva", "21.00")

    # Orden cronológico; las facturas sin fecha, al final. Nunca las de otra cuenta.
    assert numbers(api, user) == ["A", "B", "D", "C", "E"]
    assert numbers(api, other) == ["OTRA"]

    assert numbers(api, user, date_from="2026-02-01", date_to="2026-03-05") == ["B", "D"]
    assert numbers(api, user, supplier_id=[acme]) == ["A", "C"]
    assert numbers(api, user, supplier_id=[acme, beta]) == ["A", "B", "C"]
    assert numbers(api, user, category=[tech, office]) == ["A", "B"]
    assert numbers(api, user, category=["none"]) == ["D", "C", "E"]
    assert numbers(api, user, category=[tech, "none"]) == ["A", "D", "C", "E"]
    assert numbers(api, user, status=["validated"]) == ["A", "B", "C", "E"]
    assert numbers(api, user, payment="paid") == ["B"]
    assert numbers(api, user, payment="overdue") == ["C"]
    assert numbers(api, user, id=[b, a]) == ["A", "B"]
    # Una selección con facturas de otra cuenta solo exporta las propias.
    foreign = await seed(db, other, invoice_number="AJENA")
    assert numbers(api, user, id=[a, foreign]) == ["A"]

    body = export(
        api,
        user,
        "json",
        category=[tech],
        supplier_id=[acme],
        date_from="2026-01-01",
        date_to="2026-01-31",
    ).json()
    assert body["filters"] == {
        "Periodo (fecha de emisión)": "01/01/2026 – 31/01/2026",
        "Proveedores": "Acme S.L.",
        "Categorías": "Tecnología",
        "Estados": "Todos",
    }
    (first,) = body["invoices"]
    assert first["category"] == "Tecnología" and first["total"] == "100.00"
    assert first["taxes"] == [{"kind": "iva", "rate": "21.00", "base": "100.00", "amount": "21.00"}]


async def test_formats_headers_audit_and_formula_protection(
    api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    await seed(
        db,
        user,
        invoice_number="=1+1",
        supplier_name='=HYPERLINK("http://x.invalid")',
        issue_date=date(2026, 5, 5),
        total=Decimal("-12.50"),
    )

    r = export(api, user, "csv")
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-export-count"] == "1"
    assert r.headers["content-disposition"] == (
        f'attachment; filename="finesba-facturas-{TODAY:%Y-%m-%d}.csv"'
    )
    header, row = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=";"))
    col = {name: i for i, name in enumerate(header)}
    assert row[col["Número"]] == "'=1+1"
    assert row[col["Proveedor"]] == '\'=HYPERLINK("http://x.invalid")'
    assert row[col["Total"]] == "-12,50"

    xlsx = export(api, user, "xlsx")
    assert xlsx.headers["content-type"].startswith("application/vnd.openxmlformats")
    cell = load_workbook(io.BytesIO(xlsx.content))["Facturas"]["A2"]
    assert cell.value == "=1+1" and cell.data_type == "s" and cell.quotePrefix

    pdf = export(api, user, "pdf")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    assert "finesba-informe-" in pdf.headers["content-disposition"]

    # Cada exportación queda registrada (quién, formato y cuántas facturas).
    org = await org_of(db, user)
    async with db.admin_session() as s:
        logged = (
            (
                await s.execute(
                    text(
                        "select changes from audit_logs where organization_id = :o "
                        "and action = 'invoices.exported' order by created_at"
                    ),
                    {"o": org},
                )
            )
            .scalars()
            .all()
        )
    assert [entry["format"] for entry in logged] == ["csv", "xlsx", "pdf"]
    assert all(entry["count"] == 1 for entry in logged)


async def test_viewer_can_export(api: TestClient, db: Database, make_user: MakeUser) -> None:
    owner, viewer = make_user(), make_user()
    await seed(db, owner, invoice_number="V-1")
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
    assert numbers(api, viewer) == ["V-1"]


async def test_invalid_requests_and_limit(
    api: TestClient, db: Database, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = make_user()
    url = "/v1/exports/invoices"
    assert api.get(url, params={"format": "json"}).status_code == 401
    for params in (
        {"format": "xml"},
        {},
        {"format": "csv", "category": "otra"},
        {"format": "csv", "status": "borrador"},
        {"format": "csv", "supplier_id": "no-es-uuid"},
    ):
        assert api.get(url, headers=user.headers, params=params).status_code == 422, params
    r = api.get(
        url,
        headers=user.headers,
        params={"format": "csv", "date_from": "2026-05-01", "date_to": "2026-04-01"},
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_period"

    await seed(db, user, invoice_number="1")
    await seed(db, user, invoice_number="2")
    monkeypatch.setattr(exports, "MAX_EXPORT_ROWS", 1)
    r = api.get(url, headers=user.headers, params={"format": "csv"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "export_too_large"
    # Acotando, sí se puede.
    body = json.loads(export(api, user, "json", id=[str(uuid.uuid4())]).content)
    assert body["count"] == 0
