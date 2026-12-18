"""Modelos ORM que reflejan el esquema definido en supabase/migrations.

Las migraciones SQL son la única fuente de verdad: estos modelos no crean
tablas, solo describen las columnas que la API usa. Un test de integración
comprueba que coinciden con la base de datos real.
"""

import uuid
from datetime import date as date_type
from datetime import datetime
from decimal import Decimal
from typing import Any, ClassVar

from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, ENUM, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ORG_ROLES = ("owner", "admin", "member", "viewer")
INVOICE_STATUSES = ("pending_processing", "processing", "failed", "needs_review", "validated")
JOB_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        uuid.UUID: UUID(as_uuid=True),
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
    }


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    name: Mapped[str] = mapped_column(String(200))
    tax_id: Mapped[str | None] = mapped_column(String(20))
    is_personal: Mapped[bool] = mapped_column(Boolean, server_default="false")
    is_demo: Mapped[bool] = mapped_column(Boolean, server_default="false")
    demo_expires_at: Mapped[datetime | None]  # solo en las demo (Fase 13)
    created_by: Mapped[uuid.UUID | None]


class OrganizationMember(TimestampMixin, Base):
    __tablename__ = "organization_members"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(ENUM(*ORG_ROLES, name="org_role", create_type=False))


class Profile(TimestampMixin, Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    full_name: Mapped[str | None] = mapped_column(String(120))
    default_organization_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="SET NULL")
    )


class UserSettings(TimestampMixin, Base):
    __tablename__ = "user_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    theme: Mapped[str] = mapped_column(String, server_default="system")
    locale: Mapped[str] = mapped_column(String, server_default="es-ES")
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR")
    email_notifications: Mapped[bool] = mapped_column(Boolean, server_default="true")
    ai_provider: Mapped[str] = mapped_column(String, server_default="rules")
    external_ai_consent_at: Mapped[datetime | None]


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[uuid.UUID | None]
    actor_id: Mapped[uuid.UUID | None]
    action: Mapped[str] = mapped_column(Text)
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None]
    changes: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Document(TimestampMixin, Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    uploaded_by: Mapped[uuid.UUID | None]
    storage_path: Mapped[str] = mapped_column(String(500), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)


class ProcessingJob(TimestampMixin, Base):
    __tablename__ = "processing_jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID]
    status: Mapped[str] = mapped_column(
        ENUM(*JOB_STATUSES, name="job_status", create_type=False), server_default="queued"
    )
    attempt: Mapped[int] = mapped_column(Integer, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, server_default="3")
    run_after: Mapped[datetime] = mapped_column(server_default=func.now())
    locked_at: Mapped[datetime | None]
    locked_by: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    error_code: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)


class Invoice(TimestampMixin, Base):
    """Columnas que usa la API (direcciones, descuentos y forma de pago aún no se usan)."""

    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    document_id: Mapped[uuid.UUID | None]
    status: Mapped[str] = mapped_column(
        ENUM(*INVOICE_STATUSES, name="invoice_status", create_type=False),
        server_default="pending_processing",
    )
    invoice_number: Mapped[str | None] = mapped_column(String(60))
    issue_date: Mapped[date_type | None] = mapped_column(Date)
    due_date: Mapped[date_type | None] = mapped_column(Date)
    supplier_name: Mapped[str | None] = mapped_column(String(200))
    supplier_tax_id: Mapped[str | None] = mapped_column(String(20))
    supplier_iban: Mapped[str | None] = mapped_column(String(34))
    customer_name: Mapped[str | None] = mapped_column(String(200))
    customer_tax_id: Mapped[str | None] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR")
    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    tax_total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    withholding_total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    supplier_id: Mapped[uuid.UUID | None]
    category_id: Mapped[uuid.UUID | None]
    payment_status: Mapped[str] = mapped_column(
        ENUM("pending", "paid", name="payment_status", create_type=False),
        server_default="pending",
    )
    paid_at: Mapped[date_type | None] = mapped_column(Date)
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    notes: Mapped[str | None] = mapped_column(Text)
    validated_at: Mapped[datetime | None]
    validated_by: Mapped[uuid.UUID | None]
    created_by: Mapped[uuid.UUID | None]


class InvoiceTax(TimestampMixin, Base):
    __tablename__ = "invoice_taxes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID]
    invoice_id: Mapped[uuid.UUID]
    position: Mapped[int] = mapped_column(Integer, server_default="0")
    kind: Mapped[str] = mapped_column(Text)
    rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    base: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # puede faltar en el borrador
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID]
    name: Mapped[str] = mapped_column(Text)
    tax_id: Mapped[str | None] = mapped_column(Text)
    # Columna generada en PostgreSQL: SQLAlchemy nunca la escribe.
    normalized_tax_id: Mapped[str | None] = mapped_column(
        Text,
        Computed(
            "nullif(upper(regexp_replace(tax_id, '[^A-Za-z0-9]', '', 'g')), '')", persisted=True
        ),
    )
    iban: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    default_category_id: Mapped[uuid.UUID | None]


class Category(TimestampMixin, Base):
    __tablename__ = "categories"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID | None]  # None = categoría común del sistema
    name: Mapped[str] = mapped_column(Text)
    slug: Mapped[str] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(Text)


class ValidationAlert(Base):
    __tablename__ = "validation_alerts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID]
    invoice_id: Mapped[uuid.UUID]
    code: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(
        ENUM("info", "warning", "error", name="alert_severity", create_type=False)
    )
    field: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    resolved_at: Mapped[datetime | None]
    resolved_by: Mapped[uuid.UUID | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ExtractionRecord(Base):
    """Resultado de cada intento de extracción (histórico, uno por trabajo)."""

    __tablename__ = "extraction_results"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID]
    job_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    document_id: Mapped[uuid.UUID]
    provider: Mapped[str] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    text_source: Mapped[str] = mapped_column(Text)
    raw_text: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any]]
    evidence: Mapped[dict[str, Any]] = mapped_column(server_default="{}")
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_eur: Mapped[Decimal] = mapped_column(Numeric(10, 6), server_default="0")
    # Proveedor elegido por la persona y, si no se pudo usar, por qué (Fase 10).
    requested_provider: Mapped[str | None] = mapped_column(Text)
    fallback_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class AssistantQuery(Base):
    """Cada pregunta al asistente (sin su texto): uso y coste (Fase 11)."""

    __tablename__ = "assistant_queries"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    organization_id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID]
    tool: Mapped[str] = mapped_column(Text)
    engine: Mapped[str] = mapped_column(Text)
    fallback_reason: Mapped[str | None] = mapped_column(Text)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_eur: Mapped[Decimal] = mapped_column(Numeric(10, 6), server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
