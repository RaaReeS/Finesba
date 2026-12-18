"""Adaptadores de IA con un transporte HTTP simulado: nunca se llama a internet."""

import json
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx2 as httpx
import pytest

from app.core.config import Settings
from app.extraction.llm.clients import (
    GeminiClient,
    LlmOutputError,
    LlmRejectedError,
    LlmTemporaryError,
    OllamaClient,
    OpenAiClient,
    _gemini_schema,
    parse_json,
)
from app.extraction.llm.extractor import output_schema
from app.extraction.llm.providers import build_client, catalog, cost_eur, estimate_cost
from tests.conftest import make_settings

SCHEMA = output_schema()
Handler = Callable[[httpx.Request], httpx.Response]


class Recorder:
    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def body(self, index: int = 0) -> Any:
        return json.loads(self.requests[index].content)


def client_kw(sleeps: list[float]) -> dict[str, Any]:
    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return {"timeout": 5, "max_retries": 2, "max_output_tokens": 1000, "sleep": sleep}


def http(recorder: Recorder) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(recorder))


OPENAI_OK = {
    "choices": [{"message": {"content": '{"a": 1}'}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 1200, "completion_tokens": 300},
}


async def test_openai_request_and_usage() -> None:
    rec = Recorder(httpx.Response(200, json=OPENAI_OK))
    sleeps: list[float] = []
    async with http(rec) as h:
        reply = await OpenAiClient(
            h, "https://api.example/v1", "sk-test", "modelo-x", **client_kw(sleeps)
        ).complete("sistema", "usuario", SCHEMA)
    assert reply.content == '{"a": 1}' and reply.input_tokens == 1200 and reply.output_tokens == 300
    request = rec.requests[0]
    assert str(request.url) == "https://api.example/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-test"
    body = rec.body()
    assert body["model"] == "modelo-x" and body["store"] is False
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["messages"][0] == {"role": "system", "content": "sistema"}
    assert body["max_completion_tokens"] == 1000


async def test_temporary_errors_are_retried_a_limited_number_of_times() -> None:
    rec = Recorder(
        httpx.ConnectError("sin red"),
        httpx.Response(503),
        httpx.Response(200, json=OPENAI_OK),
    )
    sleeps: list[float] = []
    async with http(rec) as h:
        reply = await OpenAiClient(h, "https://x/v1", "k", "m", **client_kw(sleeps)).complete(
            "s", "u", SCHEMA
        )
    assert reply.input_tokens == 1200
    assert len(rec.requests) == 3 and sleeps == [1.0, 2.0]

    rec = Recorder(*(httpx.Response(429) for _ in range(3)))
    sleeps = []
    async with http(rec) as h:
        with pytest.raises(LlmTemporaryError):
            await OpenAiClient(h, "https://x/v1", "k", "m", **client_kw(sleeps)).complete(
                "s", "u", SCHEMA
            )
    assert len(rec.requests) == 3  # 1 intento + 2 reintentos, ni uno más


@pytest.mark.parametrize("status", [400, 401, 403, 404])
async def test_client_errors_are_not_retried(status: int) -> None:
    rec = Recorder(httpx.Response(status, json={"error": "x"}))
    sleeps: list[float] = []
    async with http(rec) as h:
        with pytest.raises(LlmRejectedError):
            await OpenAiClient(h, "https://x/v1", "k", "m", **client_kw(sleeps)).complete(
                "s", "u", SCHEMA
            )
    assert len(rec.requests) == 1 and sleeps == []


@pytest.mark.parametrize(
    ("payload", "error"),
    [
        ({"choices": [{"message": {"refusal": "no"}, "finish_reason": "stop"}]}, LlmRejectedError),
        ({"choices": [{"message": {"content": "{"}, "finish_reason": "length"}]}, LlmOutputError),
        ({"choices": []}, LlmOutputError),
        ({"choices": [{"message": {"content": "  "}, "finish_reason": "stop"}]}, LlmOutputError),
    ],
)
async def test_openai_unusable_replies(payload: dict[str, Any], error: type[Exception]) -> None:
    rec = Recorder(httpx.Response(200, json=payload))
    async with http(rec) as h:
        with pytest.raises(error):
            await OpenAiClient(h, "https://x/v1", "k", "m", **client_kw([])).complete(
                "s", "u", SCHEMA
            )


async def test_gemini_key_goes_in_a_header_and_schema_is_converted() -> None:
    ok = {
        "candidates": [{"content": {"parts": [{"text": "{}"}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5},
    }
    rec = Recorder(httpx.Response(200, json=ok))
    async with http(rec) as h:
        reply = await GeminiClient(
            h, "https://gen.example/v1beta", "clave-secreta", "gemini-x", **client_kw([])
        ).complete("s", "u", SCHEMA)
    assert (reply.input_tokens, reply.output_tokens) == (10, 5)
    request = rec.requests[0]
    assert str(request.url) == "https://gen.example/v1beta/models/gemini-x:generateContent"
    assert "clave-secreta" not in str(request.url)  # nunca en la URL (acaba en registros)
    assert request.headers["x-goog-api-key"] == "clave-secreta"
    config = rec.body()["generationConfig"]
    assert config["temperature"] == 0 and config["responseMimeType"] == "application/json"
    invoice_number = config["responseSchema"]["properties"]["invoice_number"]
    assert invoice_number["properties"]["value"] == {"type": "string", "nullable": True}
    assert "additionalProperties" not in json.dumps(config["responseSchema"])


@pytest.mark.parametrize(
    ("payload", "error"),
    [
        ({"promptFeedback": {"blockReason": "SAFETY"}}, LlmRejectedError),
        ({"candidates": [{"finishReason": "SAFETY"}]}, LlmRejectedError),
        ({"candidates": [{"finishReason": "MAX_TOKENS"}]}, LlmOutputError),
        ({"candidates": []}, LlmOutputError),
    ],
)
async def test_gemini_unusable_replies(payload: dict[str, Any], error: type[Exception]) -> None:
    rec = Recorder(httpx.Response(200, json=payload))
    async with http(rec) as h:
        with pytest.raises(error):
            await GeminiClient(h, "https://g/v1beta", "k", "m", **client_kw([])).complete(
                "s", "u", SCHEMA
            )


async def test_ollama_request() -> None:
    ok = {"message": {"content": "{}"}, "prompt_eval_count": 50, "eval_count": 20, "done": True}
    rec = Recorder(httpx.Response(200, json=ok))
    async with http(rec) as h:
        reply = await OllamaClient(h, "http://ollama:11434/", "llama", **client_kw([])).complete(
            "s", "u", SCHEMA
        )
    assert (reply.input_tokens, reply.output_tokens) == (50, 20)
    assert str(rec.requests[0].url) == "http://ollama:11434/api/chat"
    body = rec.body()
    assert body["stream"] is False and body["format"] == SCHEMA
    assert body["options"] == {"temperature": 0, "num_predict": 1000}


def test_output_schema_is_valid_for_strict_mode() -> None:
    """OpenAI estricto: cada objeto declara todas sus propiedades como obligatorias."""

    def check(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for value in node.values():
                check(value)
        elif isinstance(node, list):
            for value in node:
                check(value)

    check(SCHEMA)


def test_gemini_schema_conversion() -> None:
    converted = _gemini_schema({"type": ["integer", "null"], "additionalProperties": False})
    assert converted == {"type": "integer", "nullable": True}


def test_parse_json_accepts_fenced_json() -> None:
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(LlmOutputError):
        parse_json("No puedo ayudarte con eso.")


def ai_settings(**values: Any) -> Settings:
    # Sin nada de IA salvo lo indicado, aunque el entorno tenga variables.
    none = {"ollama_url": None, "openai_api_key": None, "gemini_api_key": None}
    return make_settings(**{**none, **values})


def test_catalog_requires_model_key_and_prices() -> None:
    assert not any(p.configured for p in catalog(ai_settings()).values())
    # Clave y modelo sin precios: no se ofrece (no se podría controlar el gasto).
    no_prices = catalog(ai_settings(openai_api_key="k", openai_model="m"))
    assert not no_prices["openai"].configured
    full = catalog(
        ai_settings(
            openai_api_key="k",
            openai_model="m",
            openai_eur_per_mtok_input="0.40",
            openai_eur_per_mtok_output="1.60",
            ollama_url="http://localhost:11434",
            ollama_model="llama",
        )
    )
    assert full["openai"].configured and full["openai"].external
    assert full["ollama"].configured and not full["ollama"].external
    assert not full["gemini"].configured
    with pytest.raises(ValueError, match="no está configurado"):
        build_client("gemini", ai_settings(), httpx.AsyncClient())


def test_costs_use_decimal() -> None:
    info = catalog(
        ai_settings(
            gemini_api_key="k",
            gemini_model="m",
            gemini_eur_per_mtok_input="0.10",
            gemini_eur_per_mtok_output="0.40",
        )
    )["gemini"]
    # 1.500 tokens × 0,10 €/M + 500 × 0,40 €/M = 0,00015 + 0,0002 = 0,00035 €
    assert cost_eur(info, 1500, 500) == Decimal("0.000350")
    # Estimación previa: 3 caracteres por token, redondeando hacia arriba, y salida máxima.
    assert estimate_cost(info, 3001, 1000) == cost_eur(info, 1001, 1000)
