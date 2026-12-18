"""Catálogo de proveedores de IA según la configuración, y cálculo de costes.

Un proveedor está disponible solo si el servidor lo tiene configurado:
- Ollama: URL y modelo. Local: el texto no sale de tu infraestructura y no
  tiene coste por uso.
- OpenAI y Gemini: clave, modelo y precios. Son servicios externos de pago por
  uso; sin precios no se ofrecen, porque no se podría controlar el gasto.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

import httpx2 as httpx

from app.core.config import Settings
from app.extraction.llm.clients import (
    GeminiClient,
    LlmClient,
    OllamaClient,
    OpenAiClient,
    ProviderId,
)

AiProvider = Literal["rules", "ollama", "openai", "gemini"]
EXTERNAL: tuple[ProviderId, ...] = ("openai", "gemini")
MILLION = Decimal(1_000_000)
COST_STEP = Decimal("0.000001")  # columna numeric(10, 6)
# El worker y el API crean así los clientes; las pruebas los sustituyen.
LlmFactory = Callable[[ProviderId], LlmClient]
# Para estimar antes de llamar: unos 3 caracteres por token en español (por exceso).
CHARS_PER_TOKEN = 3


@dataclass(frozen=True)
class ProviderInfo:
    id: ProviderId
    label: str
    external: bool
    configured: bool
    model: str | None
    eur_per_mtok_input: Decimal
    eur_per_mtok_output: Decimal


def catalog(settings: Settings) -> dict[ProviderId, ProviderInfo]:
    s = settings
    zero = Decimal(0)
    return {
        "ollama": ProviderInfo(
            id="ollama",
            label="Ollama (modelo local)",
            external=False,
            configured=bool(s.ollama_url and s.ollama_model),
            model=s.ollama_model,
            eur_per_mtok_input=zero,
            eur_per_mtok_output=zero,
        ),
        "openai": ProviderInfo(
            id="openai",
            label="OpenAI",
            external=True,
            configured=bool(
                s.openai_api_key
                and s.openai_model
                and s.openai_eur_per_mtok_input is not None
                and s.openai_eur_per_mtok_output is not None
            ),
            model=s.openai_model,
            eur_per_mtok_input=s.openai_eur_per_mtok_input or zero,
            eur_per_mtok_output=s.openai_eur_per_mtok_output or zero,
        ),
        "gemini": ProviderInfo(
            id="gemini",
            label="Google Gemini",
            external=True,
            configured=bool(
                s.gemini_api_key
                and s.gemini_model
                and s.gemini_eur_per_mtok_input is not None
                and s.gemini_eur_per_mtok_output is not None
            ),
            model=s.gemini_model,
            eur_per_mtok_input=s.gemini_eur_per_mtok_input or zero,
            eur_per_mtok_output=s.gemini_eur_per_mtok_output or zero,
        ),
    }


def build_client(provider: ProviderId, settings: Settings, http: httpx.AsyncClient) -> LlmClient:
    """Cliente del proveedor. Solo se llama con proveedores configurados."""
    if not catalog(settings)[provider].configured:
        raise ValueError(f"El proveedor {provider} no está configurado")
    common = {
        "timeout": settings.ai_timeout_seconds,
        "max_retries": settings.ai_max_retries,
        "max_output_tokens": settings.ai_max_output_tokens,
    }
    s = settings
    if provider == "ollama" and s.ollama_url and s.ollama_model:
        return OllamaClient(http, str(s.ollama_url), s.ollama_model, **common)
    if provider == "openai" and s.openai_api_key and s.openai_model:
        key = s.openai_api_key.get_secret_value()
        return OpenAiClient(http, str(s.openai_base_url), key, s.openai_model, **common)
    if provider == "gemini" and s.gemini_api_key and s.gemini_model:
        key = s.gemini_api_key.get_secret_value()
        return GeminiClient(http, str(s.gemini_base_url), key, s.gemini_model, **common)
    raise ValueError(f"Proveedor desconocido: {provider}")


def cost_eur(info: ProviderInfo, input_tokens: int, output_tokens: int) -> Decimal:
    """Coste de una llamada con los tokens que informa el proveedor (Decimal, 6 decimales)."""
    cost = (
        Decimal(input_tokens) * info.eur_per_mtok_input
        + Decimal(output_tokens) * info.eur_per_mtok_output
    ) / MILLION
    return cost.quantize(COST_STEP, rounding=ROUND_HALF_UP)


def estimate_cost(info: ProviderInfo, prompt_chars: int, max_output_tokens: int) -> Decimal:
    """Coste máximo esperado antes de llamar: entrada por exceso y salida al máximo."""
    input_tokens = -(-prompt_chars // CHARS_PER_TOKEN)  # redondeo hacia arriba
    return cost_eur(info, input_tokens, max_output_tokens)
