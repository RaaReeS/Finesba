"""Elección del proveedor de IA, consentimiento y consumo."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

AiProviderId = Literal["rules", "ollama", "openai", "gemini"]


class AiProviderOut(BaseModel):
    id: AiProviderId
    label: str
    # Externo: el texto de la factura se envía a un servicio de terceros.
    external: bool
    # Configurado en este servidor (si no, no se puede elegir).
    available: bool
    model: str | None
    # Euros por millón de tokens, como texto exacto; null si no tiene coste por uso.
    eur_per_mtok_input: str | None = None
    eur_per_mtok_output: str | None = None


class AiUsageOut(BaseModel):
    """Consumo de la organización activa (hora de España)."""

    documents_today: int
    daily_limit: int
    documents_month: int
    # Preguntas al asistente interpretadas con IA este mes (Fase 11).
    questions_month: int
    # Texto con 4 decimales: el coste de una factura suele ser de céntimos.
    cost_month_eur: str
    budget_eur: str


class AiSettingsOut(BaseModel):
    provider: AiProviderId
    consent_at: datetime | None
    # En una cuenta demo solo se usan reglas (sin servicios de IA de pago).
    demo: bool = False
    providers: list[AiProviderOut]
    usage: AiUsageOut


class AiSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: AiProviderId
    # Obligatorio y true para elegir un proveedor externo.
    consent: bool = False
