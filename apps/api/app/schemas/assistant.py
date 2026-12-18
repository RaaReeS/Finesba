"""Esquemas del asistente (Fase 11)."""

import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.invoices import MoneyOut


class AssistantQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=2, max_length=300)

    @field_validator("question")
    @classmethod
    def _clean(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Escribe una pregunta.")
        return value


class PeriodOut(BaseModel):
    start: date
    end: date
    label: str


class FigureOut(BaseModel):
    label: str
    value: str


class ReferenceOut(BaseModel):
    id: uuid.UUID
    supplier_name: str | None
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    total: MoneyOut
    currency: str


class AssistantAnswerOut(BaseModel):
    question: str
    # Función que respondió, o None si no se entendió la pregunta.
    tool: str | None
    text: str
    period: PeriodOut | None
    figures: list[FigureOut]
    references: list[ReferenceOut]
    total_references: int
    notes: list[str]
    suggestions: list[str]
    # Con qué se interpretó la pregunta: las cifras las calcula siempre Finesba.
    engine: str
    requested_engine: str
    fallback_reason: str | None
