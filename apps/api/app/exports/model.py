"""Datos que se exportan: independientes de la base de datos y del formato."""

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

STATUS_LABELS = {
    "pending_processing": "En cola",
    "processing": "Procesando",
    "failed": "Error al procesar",
    "needs_review": "Pendiente de revisión",
    "validated": "Confirmada",
}
PAYMENT_LABELS = {"pending": "Pendiente", "paid": "Pagada", "overdue": "Vencida"}
TAX_LABELS = {
    "iva": "IVA",
    "igic": "IGIC",
    "ipsi": "IPSI",
    "irpf": "IRPF",
    "recargo_equivalencia": "Recargo de equivalencia",
}


@dataclass(frozen=True)
class ExportTax:
    kind: str
    rate: Decimal | None
    base: Decimal | None
    amount: Decimal

    @property
    def label(self) -> str:
        return TAX_LABELS.get(self.kind, self.kind.upper())


@dataclass(frozen=True)
class ExportInvoice:
    id: uuid.UUID
    status: str
    payment_status: str  # pending | paid | overdue (calculado a la fecha de hoy)
    invoice_number: str | None
    issue_date: date | None
    due_date: date | None
    paid_at: date | None
    supplier_name: str | None
    supplier_tax_id: str | None
    category: str | None
    subtotal: Decimal | None
    tax_total: Decimal | None
    withholding_total: Decimal | None
    total: Decimal | None
    currency: str
    tags: tuple[str, ...]
    notes: str | None
    created_at: datetime
    taxes: tuple[ExportTax, ...] = ()

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def payment_label(self) -> str:
        # El pago solo tiene sentido en facturas confirmadas.
        return PAYMENT_LABELS[self.payment_status] if self.status == "validated" else ""


@dataclass(frozen=True)
class ExportMeta:
    organization: str
    generated_at: datetime  # hora de España
    filters: tuple[tuple[str, str], ...]  # («Periodo», «01/01/2026 – 31/12/2026»), …
    invoices: tuple[ExportInvoice, ...] = field(default=())
