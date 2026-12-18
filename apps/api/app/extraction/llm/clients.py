"""Adaptadores HTTP de cada proveedor de IA, con una interfaz común.

Cada adaptador traduce una petición «instrucciones + texto + esquema JSON» al
formato de su API y devuelve el texto de la respuesta y los tokens consumidos.

Errores:
- `LlmTemporaryError`: red, tiempo agotado, 429 o 5xx. Se reintenta pocas veces
  con espera creciente; si sigue fallando, la factura se lee con reglas.
- `LlmRejectedError`: clave inválida, modelo inexistente, contenido bloqueado…
  Reintentar no sirve.
- `LlmOutputError`: la respuesta no es el JSON pedido (o se cortó).

Las claves viajan en cabeceras (nunca en la URL, que acaba en registros) y nunca
se registran.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol
from urllib.parse import quote

import httpx2 as httpx

logger = logging.getLogger(__name__)

ProviderId = Literal["ollama", "openai", "gemini"]
JsonSchema = dict[str, Any]


class LlmError(Exception):
    reason = "unavailable"


class LlmTemporaryError(LlmError):
    reason = "unavailable"


class LlmRejectedError(LlmError):
    reason = "rejected"


class LlmOutputError(LlmError):
    reason = "invalid_output"


@dataclass(frozen=True)
class LlmReply:
    content: str
    input_tokens: int | None
    output_tokens: int | None


class LlmClient(Protocol):
    provider: ProviderId
    model: str

    async def complete(self, system: str, user: str, schema: JsonSchema) -> LlmReply: ...


Sleep = Callable[[float], Awaitable[None]]


class _HttpClient:
    """Base común: POST JSON con reintentos limitados para los fallos temporales."""

    provider: ProviderId

    def __init__(
        self,
        http: httpx.AsyncClient,
        model: str,
        *,
        timeout: float,
        max_retries: int,
        max_output_tokens: int,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.http = http
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.max_output_tokens = max_output_tokens
        self._sleep = sleep

    async def _post(self, url: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
        attempts = self.max_retries + 1
        for attempt in range(1, attempts + 1):
            try:
                response = await self.http.post(
                    url, json=body, headers=headers, timeout=self.timeout
                )
            except httpx.HTTPError as exc:  # red o tiempo agotado
                error: LlmError = LlmTemporaryError(f"{self.provider}: {type(exc).__name__}")
            else:
                if response.status_code < 300:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise LlmOutputError(f"{self.provider}: respuesta no JSON") from exc
                if response.status_code == 429 or response.status_code >= 500:
                    error = LlmTemporaryError(f"{self.provider}: HTTP {response.status_code}")
                else:
                    # 400/401/403/404: configuración o petición; reintentar no cambia nada.
                    raise LlmRejectedError(f"{self.provider}: HTTP {response.status_code}")
            if attempt < attempts:
                delay = 2.0 ** (attempt - 1)  # 1 s, 2 s, 4 s…
                logger.warning(
                    "Fallo temporal del proveedor de IA; se reintenta",
                    extra={"provider": self.provider, "attempt": attempt, "delay": delay},
                )
                await self._sleep(delay)
        raise error


def _text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LlmOutputError("respuesta vacía")
    return value


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and value >= 0 else None


class OllamaClient(_HttpClient):
    """Ollama (local): `POST /api/chat` con salida estructurada (`format`)."""

    provider: ProviderId = "ollama"

    def __init__(self, http: httpx.AsyncClient, base_url: str, model: str, **kw: Any) -> None:
        super().__init__(http, model, **kw)
        self.base_url = base_url.rstrip("/")

    async def complete(self, system: str, user: str, schema: JsonSchema) -> LlmReply:
        data = await self._post(
            f"{self.base_url}/api/chat",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "stream": False,
                "format": schema,
                "options": {"temperature": 0, "num_predict": self.max_output_tokens},
            },
            {},
        )
        if data.get("done_reason") == "length":
            raise LlmOutputError("ollama: respuesta cortada")
        return LlmReply(
            content=_text((data.get("message") or {}).get("content")),
            input_tokens=_int(data.get("prompt_eval_count")),
            output_tokens=_int(data.get("eval_count")),
        )


class OpenAiClient(_HttpClient):
    """OpenAI: Chat Completions con `response_format` JSON Schema estricto."""

    provider: ProviderId = "openai"

    def __init__(
        self, http: httpx.AsyncClient, base_url: str, api_key: str, model: str, **kw: Any
    ) -> None:
        super().__init__(http, model, **kw)
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def complete(self, system: str, user: str, schema: JsonSchema) -> LlmReply:
        data = await self._post(
            f"{self.base_url}/chat/completions",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "invoice", "strict": True, "schema": schema},
                },
                "max_completion_tokens": self.max_output_tokens,
                "store": False,  # que el proveedor no guarde la conversación para otros usos
            },
            {"Authorization": f"Bearer {self._api_key}"},
        )
        try:
            choice = data["choices"][0]
            message = choice["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmOutputError("openai: respuesta sin contenido") from exc
        if message.get("refusal"):
            raise LlmRejectedError("openai: el modelo rechazó la petición")
        if choice.get("finish_reason") == "length":
            raise LlmOutputError("openai: respuesta cortada")
        usage = data.get("usage") or {}
        return LlmReply(
            content=_text(message.get("content")),
            input_tokens=_int(usage.get("prompt_tokens")),
            output_tokens=_int(usage.get("completion_tokens")),
        )


def _gemini_schema(schema: Any) -> Any:
    """JSON Schema → subconjunto OpenAPI de Gemini (`nullable` en vez de tipos «null»)."""
    if isinstance(schema, list):
        return [_gemini_schema(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "additionalProperties":
            continue
        if key == "type" and isinstance(value, list):
            types = [t for t in value if t != "null"]
            out["type"] = types[0]
            if "null" in value:
                out["nullable"] = True
        else:
            out[key] = _gemini_schema(value)
    return out


class GeminiClient(_HttpClient):
    """Google Gemini: `generateContent` con `responseSchema`."""

    provider: ProviderId = "gemini"

    def __init__(
        self, http: httpx.AsyncClient, base_url: str, api_key: str, model: str, **kw: Any
    ) -> None:
        super().__init__(http, model, **kw)
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key

    async def complete(self, system: str, user: str, schema: JsonSchema) -> LlmReply:
        data = await self._post(
            f"{self.base_url}/models/{quote(self.model, safe='.-_')}:generateContent",
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "temperature": 0,
                    "maxOutputTokens": self.max_output_tokens,
                    "responseMimeType": "application/json",
                    "responseSchema": _gemini_schema(schema),
                },
            },
            {"x-goog-api-key": self._api_key},
        )
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise LlmRejectedError("gemini: petición bloqueada")
        try:
            candidate = data["candidates"][0]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmOutputError("gemini: respuesta sin candidatos") from exc
        finish = candidate.get("finishReason")
        if finish == "MAX_TOKENS":
            raise LlmOutputError("gemini: respuesta cortada")
        if finish not in (None, "STOP"):
            raise LlmRejectedError(f"gemini: {finish}")
        parts = (candidate.get("content") or {}).get("parts") or []
        usage = data.get("usageMetadata") or {}
        return LlmReply(
            content=_text("".join(p.get("text", "") for p in parts if isinstance(p, dict))),
            input_tokens=_int(usage.get("promptTokenCount")),
            output_tokens=_int(usage.get("candidatesTokenCount")),
        )


def parse_json(content: str) -> Any:
    """El contenido de la respuesta como JSON (algunos modelos lo envuelven en ```)."""
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()
    try:
        return json.loads(text)
    except ValueError as exc:
        raise LlmOutputError("la respuesta no es JSON") from exc
