"""Modelos de salida de los documentos subidos."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

InvoiceStatus = Literal["pending_processing", "processing", "failed", "needs_review", "validated"]


class DuplicateOf(BaseModel):
    """Documento idéntico (mismo SHA-256) subido antes en la misma organización."""

    id: uuid.UUID
    original_filename: str
    created_at: datetime


class InvoiceSummary(BaseModel):
    """Datos leídos automáticamente, pendientes de revisión. Cualquiera puede ser null."""

    supplier_name: str | None
    invoice_number: str | None
    issue_date: date | None
    total: Decimal | None
    currency: str


class DocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    page_count: int | None
    created_at: datetime
    invoice_id: uuid.UUID | None
    status: InvoiceStatus | None
    summary: InvoiceSummary | None = None
    # Motivo del último fallo de procesamiento, redactado para el usuario.
    error_message: str | None = None


class DocumentUploaded(DocumentOut):
    duplicate_of: DuplicateOf | None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    limit: int
    offset: int


class SignedUrlOut(BaseModel):
    url: str
    expires_at: datetime
