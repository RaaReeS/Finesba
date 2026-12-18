"""IA opcional con la base de datos real: preferencias, consentimiento, límites y respaldo.

El proveedor es siempre un cliente simulado: estas pruebas nunca llaman a internet.
"""

import json
import re
import uuid
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.session import Database
from app.extraction.llm.clients import LlmClient, LlmReply, LlmTemporaryError, ProviderId
from app.extraction.schema import SCALAR_FIELDS
from app.main import create_app
from app.services.processing import Processor
from app.storage.client import StorageClient
from tests.integration.conftest import SbUser, integration_settings
from tests.integration.test_documents_api import upload
from tests.integration.test_processing import FakeOcr, invoice_pdf

MakeUser = Callable[..., SbUser]

AI = {
    "ollama_url": "http://ollama.invalid:11434",
    "ollama_model": "modelo-local",
    "openai_api_key": "sk-prueba",
    "openai_model": "modelo-prueba",
    "openai_eur_per_mtok_input": "1.00",
    "openai_eur_per_mtok_output": "4.00",
    "gemini_api_key": None,
}


@pytest.fixture
def ai_api() -> Iterator[TestClient]:
    with TestClient(create_app(integration_settings(**AI))) as client:
        yield client


class FakeLlm:
    """Responde con el proveedor y el total que aparece en el documento (y un NIF inventado)."""

    def __init__(self, provider: ProviderId, fail: bool = False) -> None:
        self.provider: ProviderId = provider
        self.model = "modelo-prueba"
        self.fail = fail
        self.calls = 0

    async def complete(self, system: str, user: str, schema: dict[str, Any]) -> LlmReply:
        self.calls += 1
        if self.fail:
            raise LlmTemporaryError("caído")
        lines = dict(re.findall(r"^\[(\d+)\] \(p\. \d+\) (.*)$", user, re.MULTILINE))
        total_line = next(int(n) for n, t in lines.items() if "TOTAL" in t)
        payload: dict[str, Any] = {n: {"value": None, "line": None} for n in SCALAR_FIELDS}
        payload["total"] = {"value": "121.00", "line": total_line}
        payload["customer_tax_id"] = {"value": "12345678Z", "line": total_line}  # inventado
        payload["taxes"] = []
        return LlmReply(json.dumps(payload), input_tokens=900, output_tokens=150)


def processor(
    db: Database, storage: StorageClient, llm: FakeLlm | None, **settings: Any
) -> Processor:
    def factory(provider: ProviderId) -> LlmClient:
        assert llm is not None and llm.provider == provider
        return llm

    return Processor(
        db,
        storage,
        integration_settings(**{**AI, **settings}),
        FakeOcr([]),
        "test-worker",
        llm=factory if llm else None,
    )


def choose(api: TestClient, user: SbUser, provider: str, consent: bool = False) -> Any:
    return api.put(
        "/v1/me/ai", headers=user.headers, json={"provider": provider, "consent": consent}
    )


async def extraction(db: Database, document_id: str) -> dict[str, Any]:
    async with db.admin_session() as s:
        row = (
            await s.execute(
                text(
                    "select provider, model, requested_provider, fallback_reason, input_tokens, "
                    "output_tokens, cost_eur, data from extraction_results where document_id = :d"
                ),
                {"d": document_id},
            )
        ).one()
    return dict(row._mapping)


# -- preferencias y consentimiento ------------------------------------------------------------
async def test_choosing_a_provider_requires_configuration_and_consent(
    ai_api: TestClient, api: TestClient, db: Database, make_user: MakeUser
) -> None:
    user = make_user()
    body = ai_api.get("/v1/me/ai", headers=user.headers).json()
    assert body["provider"] == "rules" and body["consent_at"] is None
    providers = {p["id"]: p for p in body["providers"]}
    assert providers["rules"]["available"] and not providers["rules"]["external"]
    assert providers["ollama"] == {
        "id": "ollama",
        "label": "Ollama (modelo local)",
        "external": False,
        "available": True,
        "model": "modelo-local",
        "eur_per_mtok_input": None,
        "eur_per_mtok_output": None,
    }
    assert providers["openai"]["external"] and providers["openai"]["available"]
    assert providers["openai"]["eur_per_mtok_input"] == "1.00"
    assert providers["gemini"]["available"] is False and providers["gemini"]["model"] is None
    assert body["usage"] == {
        "documents_today": 0,
        "daily_limit": 100,
        "documents_month": 0,
        "questions_month": 0,
        "cost_month_eur": "0.0000",
        "budget_eur": "5.00",
    }

    r = choose(ai_api, user, "openai")
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required"
    r = choose(ai_api, user, "gemini", consent=True)
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_provider_unavailable"
    # En un servidor sin IA configurada, nada salvo las reglas está disponible.
    r = choose(api, user, "ollama")
    assert r.status_code == 422 and r.json()["error"]["code"] == "ai_provider_unavailable"

    chosen = choose(ai_api, user, "openai", consent=True).json()
    assert chosen["provider"] == "openai" and chosen["consent_at"] is not None
    # Volver a un proveedor local retira el consentimiento.
    local = choose(ai_api, user, "ollama").json()
    assert local["provider"] == "ollama" and local["consent_at"] is None
    assert choose(ai_api, user, "rules").json()["provider"] == "rules"

    assert ai_api.put("/v1/me/ai", headers=user.headers, json={"provider": "x"}).status_code == 422
    extra = {"provider": "rules", "consent_at": "2020-01-01T00:00:00Z"}
    assert ai_api.put("/v1/me/ai", headers=user.headers, json=extra).status_code == 422
    assert ai_api.get("/v1/me/ai").status_code == 401

    async with db.admin_session() as s:
        changes = (
            (
                await s.execute(
                    text(
                        "select changes from audit_logs where actor_id = :u "
                        "and action = 'settings.ai_provider_changed' order by created_at"
                    ),
                    {"u": user.uuid},
                )
            )
            .scalars()
            .all()
        )
        assert [c["to"] for c in changes] == ["openai", "ollama", "rules"]
        assert changes[0]["external_consent"] is True
        # La base de datos tampoco admite un proveedor externo sin consentimiento.
        with pytest.raises(IntegrityError):
            await s.execute(
                text(
                    "update user_settings set ai_provider = 'gemini', "
                    "external_ai_consent_at = null where user_id = :u"
                ),
                {"u": user.uuid},
            )
        await s.rollback()


# -- procesamiento ----------------------------------------------------------------------------
async def test_external_provider_reads_the_invoice_and_records_its_cost(
    ai_api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    choose(ai_api, user, "openai", consent=True)
    doc_id = upload(ai_api, user, invoice_pdf(), "factura.pdf").json()["id"]
    llm = FakeLlm("openai")
    assert await processor(db, storage, llm).run_once(uuid.UUID(doc_id))
    assert llm.calls == 1

    row = await extraction(db, doc_id)
    assert row["provider"] == "openai" and row["model"] == "modelo-prueba"
    assert row["requested_provider"] == "openai" and row["fallback_reason"] is None
    assert (row["input_tokens"], row["output_tokens"]) == (900, 150)
    # 900 × 1 €/M + 150 × 4 €/M = 0,0009 + 0,0006 = 0,0015 €
    assert row["cost_eur"] == Decimal("0.001500")
    assert row["data"]["total"] == "121.00"
    assert row["data"]["customer_tax_id"] is None  # el NIF inventado no sobrevive
    # Lo que el modelo no leyó lo completan las reglas.
    assert row["data"]["invoice_number"] == "2026-0042"

    invoice_id = next(
        i["invoice_id"] for i in ai_api.get("/v1/documents", headers=user.headers).json()["items"]
    )
    detail = ai_api.get(f"/v1/invoices/{invoice_id}", headers=user.headers).json()
    assert detail["extraction"]["provider"] == "openai"
    assert detail["extraction"]["requested_provider"] == "openai"

    usage = ai_api.get("/v1/me/ai", headers=user.headers).json()["usage"]
    assert usage["documents_month"] == 1 and usage["documents_today"] == 1
    assert usage["cost_month_eur"] == "0.0015"


@pytest.mark.parametrize(
    ("provider", "llm_fails", "settings", "reason"),
    [
        ("openai", True, {}, "unavailable"),
        ("openai", False, {"ai_monthly_budget_eur": "0"}, "budget"),
        ("ollama", False, {"ai_daily_documents": 0}, "daily_limit"),
        ("openai", False, {"openai_api_key": None}, "not_configured"),
    ],
)
async def test_falls_back_to_rules_and_says_why(
    ai_api: TestClient,
    db: Database,
    storage: StorageClient,
    make_user: MakeUser,
    provider: ProviderId,
    llm_fails: bool,
    settings: dict[str, Any],
    reason: str,
) -> None:
    user = make_user()
    choose(ai_api, user, provider, consent=True)
    doc_id = upload(ai_api, user, invoice_pdf(), "factura.pdf").json()["id"]
    llm = FakeLlm(provider, fail=llm_fails)
    assert await processor(db, storage, llm, **settings).run_once(uuid.UUID(doc_id))

    row = await extraction(db, doc_id)
    assert row["provider"] == "rules" and row["requested_provider"] == provider
    assert row["fallback_reason"] == reason and row["cost_eur"] == 0
    # La factura se lee igualmente: nunca se queda sin leer por el proveedor externo.
    assert row["data"]["total"] == "121.00"
    assert llm.calls == (1 if llm_fails else 0)


async def test_rules_users_never_reach_a_provider(
    ai_api: TestClient, db: Database, storage: StorageClient, make_user: MakeUser
) -> None:
    user = make_user()
    doc_id = upload(ai_api, user, invoice_pdf(), "factura.pdf").json()["id"]
    llm = FakeLlm("openai")
    assert await processor(db, storage, llm).run_once(uuid.UUID(doc_id))
    row = await extraction(db, doc_id)
    assert row["provider"] == "rules" and row["requested_provider"] == "rules"
    assert row["fallback_reason"] is None and llm.calls == 0
