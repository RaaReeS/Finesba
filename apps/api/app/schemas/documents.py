"""Modelos de salida de los documentos subidos."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

InvoiceStatus = Literal["pending_processing", "processing", "failed", "needs_review", "validated"]


class DuplicateOf(BaseModel):
    """Documento idéntico (mismo SHA-256) subido antes en la misma organización."""

    id: uuid.UUID
    original_filename: str
    created_at: datetime


class DocumentOut(BaseModel):
    id: uuid.UUID
    original_filename: str
    mime_type: str
    size_bytes: int
    page_count: int | None
    created_at: datetime
    invoice_id: uuid.UUID | None
    status: InvoiceStatus | None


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
