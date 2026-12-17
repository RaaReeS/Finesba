"""Esquema estricto del resultado de la extracción.

Reglas que cumple cualquier extractor (reglas hoy; LLM opcional en el futuro):
- Lo que no aparece en el documento es `null`. Nunca se rellena por deducción.
- Cada valor no nulo lleva una evidencia: la línea del documento de la que sale.
  `enforce_evidence` descarta los valores cuya evidencia no está en el texto
  o no contiene el valor.
- Los importes son Decimal y se serializan como texto ("145.20"), nunca float.
- No hay "porcentaje de confianza": el origen y las comprobaciones son lo verificable.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.dates import find_dates
from app.domain.money import find_amounts

TaxKind = Literal["iva", "igic", "recargo_equivalencia", "irpf"]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    page: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=500)


class TaxLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: TaxKind
    rate: Decimal | None = Field(default=None, ge=0, le=100)
    base: Decimal | None = None
    amount: Decimal | None = None


class InvoiceData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invoice_number: str | None = Field(default=None, max_length=60)
    issue_date: date | None = None
    due_date: date | None = None
    supplier_name: str | None = Field(default=None, max_length=200)
    supplier_tax_id: str | None = Field(default=None, max_length=20)
    supplier_iban: str | None = Field(default=None, max_length=34)
    customer_name: str | None = Field(default=None, max_length=200)
    customer_tax_id: str | None = Field(default=None, max_length=20)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    subtotal: Decimal | None = None
    tax_total: Decimal | None = None
    withholding_total: Decimal | None = None
    total: Decimal | None = None
    taxes: list[TaxLine] = Field(default_factory=list, max_length=20)


SCALAR_FIELDS: tuple[str, ...] = tuple(f for f in InvoiceData.model_fields if f != "taxes")


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: InvoiceData
    # Clave: nombre del campo ("total") o del impuesto ("taxes.0").
    evidence: dict[str, Evidence]
    provider: Literal["rules", "ollama", "openai", "gemini"]
    model: str


def _compact(text: str) -> str:
    return re.sub(r"[\s.\-/]", "", text).upper()


def _value_in_text(value: object, text: str) -> bool:
    """¿Aparece `value` en la línea de evidencia? Cada tipo se compara a su manera."""
    if isinstance(value, Decimal):
        return any(abs(amount) == abs(value) for amount, _ in find_amounts(text))
    if isinstance(value, date):
        return any(found == value for found, _ in find_dates(text))
    if not isinstance(value, str):
        return False
    if value == "EUR":
        return "€" in text or "EUR" in text.upper()
    if _compact(value) and _compact(value) in _compact(text):  # NIF, IBAN, números
        return True
    norm = " ".join(value.casefold().split())
    return norm in " ".join(text.casefold().split())


def enforce_evidence(result: ExtractionResult, lines: list[tuple[int, str]]) -> ExtractionResult:
    """Anula los valores sin evidencia o cuya evidencia no los respalda.

    Es la defensa principal contra datos inventados. Un valor solo sobrevive si:
    1. la línea que lo justifica existe literalmente en el texto del documento, y
    2. el propio valor aparece en esa línea (el importe, la fecha, el NIF…).
    """
    present = {(page, line) for page, line in lines}
    data = result.data.model_copy(deep=True)
    evidence: dict[str, Evidence] = {}

    def supported(key: str, *values: object) -> bool:
        ev = result.evidence.get(key)
        if ev is None or (ev.page, ev.text) not in present:
            return False
        return all(_value_in_text(v, ev.text) for v in values if v is not None)

    for name in SCALAR_FIELDS:
        value = getattr(data, name)
        if value is None:
            continue
        if supported(name, value):
            evidence[name] = result.evidence[name]
        else:
            setattr(data, name, None)
    kept: list[TaxLine] = []
    for index, tax in enumerate(data.taxes):
        if supported(f"taxes.{index}", tax.base, tax.amount):
            evidence[f"taxes.{len(kept)}"] = result.evidence[f"taxes.{index}"]
            kept.append(tax)
    data.taxes = kept
    return result.model_copy(update={"data": data, "evidence": evidence})
