"""Esquemas de la revisión de facturas.

Los importes llegan como texto tal y como los escribe la persona ("1.234,56") y
se convierten con `parse_user_amount`: el servidor es la única fuente de verdad
del formato y nunca se usa coma flotante. Salen como texto decimal ("1234.56").
"""

import uuid
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer

from app.domain.iban import normalize_iban
from app.domain.money import parse_user_amount
from app.domain.tax_ids import normalize_tax_id
from app.schemas.documents import InvoiceStatus

TaxKind = Literal["iva", "igic", "ipsi", "recargo_equivalencia", "irpf"]


def _money(value: object) -> object:
    if value is None or isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        if not value.strip():
            return None
        return parse_user_amount(value)  # ValueError → 422 con el campo señalado
    raise ValueError("No es un importe válido.")


def _rate(value: object) -> object:
    parsed = _money(value)
    if isinstance(parsed, Decimal) and not Decimal(0) <= parsed <= Decimal(100):
        raise ValueError("El tipo debe estar entre 0 y 100.")
    return parsed


def _text(value: object) -> object:
    if isinstance(value, str):
        cleaned = " ".join(value.split())
        return cleaned or None
    return value


def _limited(max_length: int, normalize: Callable[[str], str] | None = None) -> BeforeValidator:
    """Limpia espacios, normaliza y limita la longitud (vacío = null)."""

    def validate(value: object) -> object:
        value = _text(value)
        if isinstance(value, str):
            if normalize is not None:
                value = normalize(value)
            if len(value) > max_length:
                raise ValueError(f"Como máximo {max_length} caracteres.")
        return value

    return BeforeValidator(validate)


def _upper(value: object) -> object:
    value = _text(value)
    return value.upper() if isinstance(value, str) else value


_as_text = PlainSerializer(lambda v: None if v is None else f"{v:.2f}", return_type=str | None)
MoneyIn = Annotated[Decimal | None, BeforeValidator(_money)]
RateIn = Annotated[Decimal | None, BeforeValidator(_rate)]
MoneyOut = Annotated[Decimal | None, _as_text]
TaxId = Annotated[str | None, _limited(20, normalize_tax_id)]


class TaxLineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: TaxKind
    rate: RateIn = None
    base: MoneyIn = None
    amount: MoneyIn = None


class InvoiceFields(BaseModel):
    """Campos editables. Los mismos en la entrada y en la salida."""

    invoice_number: Annotated[str | None, _limited(60)] = None
    issue_date: date | None = None
    due_date: date | None = None
    supplier_name: Annotated[str | None, _limited(200)] = None
    supplier_tax_id: TaxId = None
    supplier_iban: Annotated[str | None, _limited(34, normalize_iban)] = None
    customer_name: Annotated[str | None, _limited(200)] = None
    customer_tax_id: TaxId = None
    currency: Annotated[str, BeforeValidator(_upper), Field(pattern=r"^[A-Z]{3}$")] = "EUR"
    subtotal: MoneyIn = None
    tax_total: MoneyIn = None
    withholding_total: MoneyIn = None
    total: MoneyIn = None
    category_id: uuid.UUID | None = None


class InvoiceDraftIn(InvoiceFields):
    model_config = ConfigDict(extra="forbid")

    taxes: list[TaxLineIn] = Field(default_factory=list, max_length=20)
    # Control de concurrencia optimista: el `updated_at` que se leyó al abrir la factura.
    expected_updated_at: datetime


class InvoiceValidateIn(InvoiceDraftIn):
    # La persona confirma que ha revisado los avisos (no se pueden saltar en silencio).
    acknowledge_warnings: bool = False


class ReopenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_updated_at: datetime


class TaxLineOut(BaseModel):
    kind: TaxKind
    rate: MoneyOut
    base: MoneyOut
    amount: MoneyOut


class FieldsOut(BaseModel):
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    supplier_name: str | None
    supplier_tax_id: str | None
    supplier_iban: str | None
    customer_name: str | None
    customer_tax_id: str | None
    currency: str
    subtotal: MoneyOut
    tax_total: MoneyOut
    withholding_total: MoneyOut
    total: MoneyOut
    category_id: uuid.UUID | None
    taxes: list[TaxLineOut]


class AlertOut(BaseModel):
    code: str
    severity: Literal["info", "warning", "error"]
    message: str
    field: str | None
    details: dict[str, Any]


class EvidenceOut(BaseModel):
    page: int
    text: str


class ExtractionOut(BaseModel):
    """Lo que leyó el extractor, para comparar con lo que se está revisando."""

    provider: str
    model: str | None
    # Lo que eligió la persona y, si no se pudo usar, por qué se leyó con reglas.
    requested_provider: str | None = None
    fallback_reason: str | None = None
    text_source: Literal["pdf_text", "ocr", "mixed"]
    created_at: datetime
    values: dict[str, Any]
    evidence: dict[str, EvidenceOut]


class DocumentRef(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    page_count: int


class InvoiceMeta(BaseModel):
    """Datos de organización: se pueden cambiar aunque la factura esté confirmada."""

    tags: list[str]
    notes: str | None
    payment_status: Literal["pending", "paid"]
    effective_payment_status: Literal["pending", "paid", "overdue"]
    paid_at: date | None


class InvoiceDetail(BaseModel):
    id: uuid.UUID
    status: InvoiceStatus
    updated_at: datetime
    validated_at: datetime | None
    supplier_id: uuid.UUID | None
    document: DocumentRef | None
    fields: FieldsOut
    extraction: ExtractionOut | None
    alerts: list[AlertOut]
    meta: InvoiceMeta
    can_edit: bool  # se puede editar ahora (estado editable y permiso de escritura)
    can_write: bool  # el rol permite modificar (p. ej. reabrir una factura confirmada)
    processing_error: str | None


class CheckOut(BaseModel):
    alerts: list[AlertOut]


class InvoiceCounts(BaseModel):
    pending_processing: int
    processing: int
    failed: int
    needs_review: int
    validated: int
    next_review_id: uuid.UUID | None
