"""Modo demo con la base de datos y Storage reales: datos, aislamiento, límites y caducidad."""

import uuid
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db.session import Database
from app.demo.data import build
from app.demo.service import _delete_demo_user, purge_expired_demos
from app.domain.dates import local_today
from app.main import create_app
from app.services.processing import Processor
from app.storage.client import StorageClient
from tests.factories import make_pdf
from tests.integration.conftest import (
    PUBLISHABLE_KEY,
    SUPABASE_URL,
    SbUser,
    integration_settings,
)
from tests.integration.test_documents_api import upload
from tests.integration.test_processing import FakeOcr

MakeUser = Callable[..., SbUser]
# Altas sin límite global en las pruebas (se ejecutan muchas veces por hora).
UNLIMITED = {"demo_signups_per_hour": 10_000, "demo_signups_per_client_per_hour": 100}


def login(email: str, password: str) -> dict[str, str]:
    r = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": PUBLISHABLE_KEY, "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=10,
    )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
async def demo_api(
    db: Database, storage: StorageClient
) -> AsyncIterator[tuple[TestClient, list[uuid.UUID]]]:
    created: list[uuid.UUID] = []
    with TestClient(create_app(integration_settings(**UNLIMITED))) as client:
        yield client, created
    for user_id in created:
        await _delete_demo_user(db, storage, user_id)


def new_demo(api: TestClient, created: list[uuid.UUID], ip: str | None = None) -> dict[str, Any]:
    r = api.post("/v1/demo/sessions", headers={"X-Client-IP": ip or uuid.uuid4().hex})
    assert r.status_code == 201, r.text
    body: dict[str, Any] = r.json()
    headers = login(body["email"], body["password"])
    me = api.get("/v1/me", headers=headers).json()
    created.append(uuid.UUID(me["id"]))
    return {"headers": headers, "me": me, **body}


async def alerts_by_number(db: Database, org_id: str) -> dict[str, set[str]]:
    async with db.admin_session() as s:
        rows = (
            await s.execute(
                text(
                    "select i.invoice_number, a.code from invoices i "
                    "join validation_alerts a on a.invoice_id = i.id "
                    "where i.organization_id = :o and i.status = 'needs_review'"
                ),
                {"o": org_id},
            )
        ).all()
    out: dict[str, set[str]] = {}
    for number, code in rows:
        out.setdefault(number, set()).add(code)
    return out


async def test_demo_account_has_fictitious_data_and_real_processing(
    demo_api: tuple[TestClient, list[uuid.UUID]],
    db: Database,
    storage: StorageClient,
    make_user: MakeUser,
) -> None:
    api, created = demo_api
    demo = new_demo(api, created)
    h = demo["headers"]
    [org] = demo["me"]["organizations"]
    assert org["is_demo"] is True and org["name"] == "Empresa Demo (datos ficticios)"
    expires = datetime.fromisoformat(org["demo_expires_at"])
    assert timedelta(hours=23) < expires - datetime.now(UTC) <= timedelta(hours=24)

    invoices = api.get("/v1/invoices", headers=h, params={"limit": 100}).json()
    assert invoices["total"] == 50
    confirmed = [i for i in invoices["items"] if i["status"] == "validated"]
    assert len(confirmed) == 42
    assert len({i["issue_date"][:7] for i in confirmed}) == 12  # 12 meses distintos
    assert {i["payment_status"] for i in confirmed} == {"paid", "pending", "overdue"}
    assert api.get("/v1/suppliers", headers=h).json()["total"] == 15
    assert len(await storage.list_folder(org["id"])) == 50

    dashboard = api.get("/v1/dashboard", headers=h).json()
    assert Decimal(dashboard["kpis"]["spend"]) > 0

    # Las 8 por revisar pasan por el procesamiento real (el worker): errores intencionados.
    processor = Processor(db, storage, integration_settings(), FakeOcr([]), "test-worker")
    while await processor.run_once():
        pass
    alerts = await alerts_by_number(db, org["id"])
    data = build(local_today())
    by_key = {i.supplier.key: i.number for i in data.invoices if i.kind == "review"}
    got = {k: alerts.get(n, set()) for k, n in by_key.items()}
    assert got == {
        "software": set(),
        "mensajeria": set(),
        "formacion": {"totals_mismatch"},
        "papeleria": {"missing_supplier", "missing_supplier_tax_id"},
        "energia": {"iban_changed"},
        "telefonia": {"possible_duplicate"},
        "publicidad": {"unusual_vat_rate"},
        "catering": {"possible_duplicate", "due_date_passed"},  # es de hace semanas
    }
    review = api.get("/v1/invoices", headers=h, params={"status": "needs_review"}).json()
    assert review["total"] == 8

    # Solo reglas: no se puede elegir un proveedor de IA.
    r = api.put("/v1/me/ai", headers=h, json={"provider": "openai", "consent": True})
    assert r.status_code == 403 and r.json()["error"]["code"] == "demo_restricted"
    assert api.get("/v1/me/ai", headers=h).json()["demo"] is True

    # Aislada: otra cuenta no ve nada de la demo.
    other = make_user()
    assert api.get("/v1/invoices", headers=other.headers).json()["total"] == 0


async def test_demo_limits(db: Database, storage: StorageClient) -> None:
    created: list[uuid.UUID] = []
    settings = integration_settings(demo_signups_per_client_per_hour=1, demo_max_documents=50)
    with TestClient(create_app(settings)) as api:
        try:
            ip = uuid.uuid4().hex
            demo = new_demo(api, created, ip)
            r = api.post("/v1/demo/sessions", headers={"X-Client-IP": ip})
            assert r.status_code == 429 and r.json()["error"]["code"] == "demo_rate_limited"
            assert r.headers["Retry-After"] == "600"
            # Tope de documentos: ya tiene 50.
            r = upload(api, demo_user(demo), make_pdf(), "real.pdf")
            assert r.status_code == 403 and r.json()["error"]["code"] == "demo_restricted"
        finally:
            for user_id in created:
                await _delete_demo_user(db, storage, user_id)

    with TestClient(create_app(integration_settings(demo_enabled=False))) as api:
        r = api.post("/v1/demo/sessions")
        assert r.status_code == 503 and r.json()["error"]["code"] == "demo_unavailable"


def demo_user(demo: dict[str, Any]) -> SbUser:
    """Adaptador mínimo para reutilizar `upload` (solo usa las cabeceras)."""

    class _User:
        headers = demo["headers"]

    return _User()  # type: ignore[return-value]


async def test_expired_demos_are_deleted_with_their_files(
    demo_api: tuple[TestClient, list[uuid.UUID]], db: Database, storage: StorageClient
) -> None:
    api, created = demo_api
    demo = new_demo(api, created)
    [org] = demo["me"]["organizations"]
    async with db.admin_session() as s:
        await s.execute(
            text(
                "update organizations set demo_expires_at = now() - interval '1 minute' "
                "where id = :o"
            ),
            {"o": org["id"]},
        )
        await s.commit()
    assert await purge_expired_demos(db, storage) >= 1
    async with db.admin_session() as s:
        left = await s.scalar(
            text("select count(*) from auth.users where id = :u"), {"u": demo["me"]["id"]}
        )
        invoices = await s.scalar(
            text("select count(*) from invoices where organization_id = :o"), {"o": org["id"]}
        )
    assert left == 0 and invoices == 0
    assert await storage.list_folder(org["id"]) == []
    created.clear()
    # Las credenciales ya no sirven.
    with pytest.raises(httpx.HTTPStatusError):
        login(demo["email"], demo["password"])
