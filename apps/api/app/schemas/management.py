"""Esquemas de la gestión: listado de facturas, proveedores y categorías.

Los datos fiscales de una factura se editan en la revisión (`schemas.invoices`).
Aquí están los datos de organización (etiquetas, notas, pago, categoría), que se
pueden cambiar también en facturas confirmadas porque no alteran sus importes.
"""

import re
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from app.domain.iban import is_valid_iban, normalize_iban
from app.schemas.documents import InvoiceStatus
from app.schemas.invoices import MoneyOut, TaxId, _limited, _text

PaymentFilter = Literal["pending", "paid", "overdue"]
InvoiceSort = Literal["issue_date", "due_date", "total", "supplier", "created"]
SupplierSort = Literal["name", "invoices", "spend", "last_invoice"]
SortOrder = Literal["asc", "desc"]

_TAG = re.compile(r"^[\w áéíóúüñ.\-/&+]{1,30}$", re.IGNORECASE)


def _tag(value: object) -> object:
    """Etiquetas en minúsculas y sin espacios sobrantes: «Urgente » = «urgente»."""
    value = _text(value)
    if not isinstance(value, str):
        raise ValueError("Etiqueta vacía.")
    value = value.lower()
    if not _TAG.fullmatch(value):
        raise ValueError("Etiqueta no válida: máximo 30 caracteres, sin comas ni símbolos raros.")
    return value


def _unique_tags(tags: list[str]) -> list[str]:
    return list(dict.fromkeys(tags))


def _notes(max_length: int) -> BeforeValidator:
    """Texto libre multilínea: conserva los saltos de línea, recorta lo demás."""

    def validate(value: object) -> object:
        if isinstance(value, str):
            lines = [" ".join(line.split()) for line in value.replace("\r\n", "\n").split("\n")]
            cleaned = "\n".join(lines).strip()
            if len(cleaned) > max_length:
                raise ValueError(f"Como máximo {max_length} caracteres.")
            return cleaned or None
        return value

    return BeforeValidator(validate)


def _required(max_length: int) -> BeforeValidator:
    """Texto obligatorio de una línea (si se envía, no puede quedar vacío)."""

    def validate(value: object) -> object:
        value = _text(value)
        if not isinstance(value, str):
            raise ValueError("Este campo es obligatorio.")
        if len(value) > max_length:
            raise ValueError(f"Como máximo {max_length} caracteres.")
        return value

    return BeforeValidator(validate)


def _iban(value: str | None) -> str | None:
    if value is not None and not is_valid_iban(value):
        raise ValueError("El IBAN no es válido (revisa el país y los dígitos de control).")
    return value


def _email(value: str | None) -> str | None:
    if value is not None and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("Correo electrónico no válido.")
    return value


Tag = Annotated[str, BeforeValidator(_tag)]
Tags = Annotated[list[Tag], Field(max_length=20), AfterValidator(_unique_tags)]
Notes = Annotated[str | None, _notes(5000)]
IbanIn = Annotated[str | None, _limited(34, normalize_iban), AfterValidator(_iban)]
HexColor = Annotated[str | None, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


class CategoryRef(BaseModel):
    id: uuid.UUID
    name: str
    color: str | None


# -- facturas --------------------------------------------------------------------
class InvoiceListItem(BaseModel):
    id: uuid.UUID
    status: InvoiceStatus
    payment_status: PaymentFilter  # efectivo: «overdue» si está pendiente y vencida
    paid_at: date | None
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    supplier_id: uuid.UUID | None
    supplier_name: str | None
    category: CategoryRef | None
    total: MoneyOut
    currency: str
    tags: list[str]
    open_alerts: int  # errores y avisos sin resolver (solo en facturas por revisar)
    document_id: uuid.UUID | None
    document_filename: str | None
    created_at: datetime


class InvoicePage(BaseModel):
    items: list[InvoiceListItem]
    total: int
    limit: int
    offset: int


class TagCount(BaseModel):
    tag: str
    count: int


class InvoiceDetailsIn(BaseModel):
    """Solo se cambian los campos enviados (PATCH)."""

    model_config = ConfigDict(extra="forbid")

    expected_updated_at: datetime
    tags: Tags | None = None
    notes: Notes = None
    payment_status: Literal["pending", "paid"] | None = None
    paid_at: date | None = None
    category_id: uuid.UUID | None = None


BulkAction = Literal["set_category", "add_tag", "remove_tag", "mark_paid", "mark_pending"]


class BulkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)]
    action: BulkAction
    category_id: uuid.UUID | None = None  # set_category (null = quitar la categoría)
    tag: Tag | None = None  # add_tag / remove_tag
    paid_at: date | None = None  # mark_paid

    @model_validator(mode="after")
    def _required_for_action(self) -> "BulkIn":
        if self.action in ("add_tag", "remove_tag") and self.tag is None:
            raise ValueError("Indica la etiqueta.")
        if self.action == "mark_paid" and self.paid_at is None:
            raise ValueError("Indica la fecha de pago.")
        return self


class BulkOut(BaseModel):
    updated: int
    # Facturas seleccionadas que no admiten la acción (p. ej. marcar como pagada
    # una factura sin confirmar). No se cambian y se informa.
    skipped: int


class HistoryEntry(BaseModel):
    action: str
    label: str
    actor: Literal["you", "member", "system"]
    created_at: datetime
    details: list[str]


# -- proveedores -------------------------------------------------------------------
class SupplierFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tax_id: TaxId = None
    iban: IbanIn = None
    email: Annotated[str | None, _limited(254), AfterValidator(_email)] = None
    phone: Annotated[str | None, _limited(30)] = None
    address: Annotated[str | None, _limited(500)] = None
    notes: Annotated[str | None, _notes(2000)] = None
    default_category_id: uuid.UUID | None = None


class SupplierIn(SupplierFields):
    name: Annotated[str, _required(200)]


class SupplierPatch(SupplierFields):
    name: Annotated[str, _required(200)] = None  # type: ignore[assignment]
    expected_updated_at: datetime


class SupplierStats(BaseModel):
    invoice_count: int
    validated_count: int
    # Suma de los totales de sus facturas confirmadas en euros. Las de otras monedas
    # no se suman (no se convierten): se indica si las hay.
    total_validated_eur: MoneyOut
    has_other_currencies: bool
    last_issue_date: date | None


class SupplierListItem(SupplierStats):
    id: uuid.UUID
    name: str
    tax_id: str | None
    iban_last4: str | None
    default_category: CategoryRef | None


class SupplierPage(BaseModel):
    items: list[SupplierListItem]
    total: int
    limit: int
    offset: int


class SupplierDetail(SupplierStats):
    id: uuid.UUID
    name: str
    tax_id: str | None
    iban: str | None
    email: str | None
    phone: str | None
    address: str | None
    notes: str | None
    default_category: CategoryRef | None
    created_at: datetime
    updated_at: datetime
    can_write: bool


# -- categorías --------------------------------------------------------------------
class CategoryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, _required(60)]
    color: HexColor = None


class CategoryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, _required(60)] = None  # type: ignore[assignment]
    color: HexColor = None


class CategoryDetail(BaseModel):
    id: uuid.UUID
    name: str
    color: str | None
    is_system: bool
    invoice_count: int
    supplier_count: int
