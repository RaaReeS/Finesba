-- ============================================================================
-- Finesba · Esquema principal
--
-- Convenciones:
--   * Claves primarias UUID (gen_random_uuid) salvo audit_logs (bigint, alto volumen).
--   * Importes monetarios en NUMERIC(14,2); cantidades y precios unitarios en
--     NUMERIC(14,4); porcentajes en NUMERIC(5,2). Nunca float.
--   * Toda tabla de negocio lleva organization_id (multiempresa). Las tablas hijas
--     lo repiten y una FK compuesta (padre_id, organization_id) garantiza que
--     coincide con el del padre: un registro nunca puede "saltar" de empresa.
--   * created_at / updated_at en timestamptz; updated_at lo mantiene un trigger.
--   * "users" es auth.users (Supabase Auth).
-- ============================================================================

create extension if not exists pg_trgm with schema extensions;

-- Funciones internas: no expuestas por la API REST de Supabase.
create schema if not exists private;

create function private.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ----------------------------------------------------------------------------
-- Tipos enumerados
-- ----------------------------------------------------------------------------
create type public.org_role as enum ('owner', 'admin', 'member', 'viewer');

-- Ciclo de vida del procesamiento de la factura (independiente del pago).
create type public.invoice_status as enum (
  'pending_processing', -- Pendiente de procesamiento
  'processing',         -- Procesando
  'failed',             -- Error de procesamiento
  'needs_review',       -- Pendiente de revisión
  'validated'           -- Validada
);

-- "Vencida" no se almacena: se deriva (pending + due_date < hoy) para que nunca
-- quede desactualizada. Ver vista invoice_payment_view más abajo.
create type public.payment_status as enum ('pending', 'paid');

create type public.job_status as enum ('queued', 'running', 'succeeded', 'failed', 'cancelled');

create type public.alert_severity as enum ('info', 'warning', 'error');

-- ----------------------------------------------------------------------------
-- Organizaciones y miembros
-- ----------------------------------------------------------------------------
create table public.organizations (
  id          uuid primary key default gen_random_uuid(),
  name        text not null check (char_length(name) between 1 and 200),
  tax_id      text check (char_length(tax_id) <= 20),
  is_personal boolean not null default false,
  is_demo     boolean not null default false,
  created_by  uuid references auth.users (id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table public.organization_members (
  organization_id uuid not null references public.organizations (id) on delete cascade,
  user_id         uuid not null references auth.users (id) on delete cascade,
  role            public.org_role not null default 'member',
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  primary key (organization_id, user_id)
);
create index organization_members_user_idx on public.organization_members (user_id);

-- ----------------------------------------------------------------------------
-- Perfil y preferencias (1:1 con auth.users)
-- ----------------------------------------------------------------------------
create table public.profiles (
  id                      uuid primary key references auth.users (id) on delete cascade,
  full_name               text check (char_length(full_name) <= 120),
  default_organization_id uuid references public.organizations (id) on delete set null,
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now()
);

create table public.user_settings (
  user_id                uuid primary key references auth.users (id) on delete cascade,
  theme                  text not null default 'system' check (theme in ('system', 'light', 'dark')),
  locale                 text not null default 'es-ES' check (locale ~ '^[a-z]{2}-[A-Z]{2}$'),
  currency               char(3) not null default 'EUR' check (currency ~ '^[A-Z]{3}$'),
  email_notifications    boolean not null default true,
  -- Proveedor de IA preferido. Los externos exigen consentimiento explícito.
  ai_provider            text not null default 'rules'
                           check (ai_provider in ('rules', 'ollama', 'openai', 'gemini')),
  external_ai_consent_at timestamptz,
  created_at             timestamptz not null default now(),
  updated_at             timestamptz not null default now(),
  constraint external_ai_requires_consent check (
    ai_provider in ('rules', 'ollama') or external_ai_consent_at is not null
  )
);

-- ----------------------------------------------------------------------------
-- Categorías: organization_id NULL = categoría del sistema (común a todos)
-- ----------------------------------------------------------------------------
create table public.categories (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid references public.organizations (id) on delete cascade,
  name            text not null check (char_length(name) between 1 and 60),
  slug            text not null check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
  color           text check (color ~ '^#[0-9a-fA-F]{6}$'),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint categories_slug_unique unique nulls not distinct (organization_id, slug)
);
create index categories_org_idx on public.categories (organization_id);

-- ----------------------------------------------------------------------------
-- Proveedores
-- ----------------------------------------------------------------------------
create table public.suppliers (
  id                  uuid primary key default gen_random_uuid(),
  organization_id     uuid not null references public.organizations (id) on delete cascade,
  name                text not null check (char_length(name) between 1 and 200),
  tax_id              text check (char_length(tax_id) <= 20),
  -- NIF/CIF normalizado (mayúsculas, sin espacios ni guiones) para detectar duplicados.
  normalized_tax_id   text generated always as (
                        nullif(upper(regexp_replace(tax_id, '[^A-Za-z0-9]', '', 'g')), '')
                      ) stored,
  address             text check (char_length(address) <= 500),
  email               text check (char_length(email) <= 254),
  phone               text check (char_length(phone) <= 30),
  iban                text check (iban ~ '^[A-Z]{2}[0-9]{2}[A-Z0-9]{10,30}$'),
  default_category_id uuid references public.categories (id) on delete set null,
  notes               text check (char_length(notes) <= 2000),
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  constraint suppliers_id_org_unique unique (id, organization_id),
  constraint suppliers_tax_id_unique unique (organization_id, normalized_tax_id)
);
create index suppliers_name_trgm_idx on public.suppliers using gin (name extensions.gin_trgm_ops);

-- ----------------------------------------------------------------------------
-- Documentos (archivo original en Supabase Storage, bucket privado)
-- ----------------------------------------------------------------------------
create table public.documents (
  id                uuid primary key default gen_random_uuid(),
  organization_id   uuid not null references public.organizations (id) on delete cascade,
  uploaded_by       uuid references auth.users (id) on delete set null,
  storage_path      text not null unique check (char_length(storage_path) <= 500),
  original_filename text not null check (char_length(original_filename) between 1 and 255),
  mime_type         text not null check (mime_type in ('application/pdf', 'image/jpeg', 'image/png')),
  size_bytes        integer not null check (size_bytes > 0),
  sha256            text not null check (sha256 ~ '^[a-f0-9]{64}$'),
  page_count        integer check (page_count > 0),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  constraint documents_id_org_unique unique (id, organization_id)
);
-- No es UNIQUE: un documento idéntico se detecta y se avisa, no se rechaza a ciegas.
create index documents_org_sha256_idx on public.documents (organization_id, sha256);

-- ----------------------------------------------------------------------------
-- Trabajos de procesamiento (cola en PostgreSQL, consumida con SKIP LOCKED)
-- ----------------------------------------------------------------------------
create table public.processing_jobs (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  document_id     uuid not null,
  status          public.job_status not null default 'queued',
  attempt         integer not null default 0 check (attempt >= 0),
  max_attempts    integer not null default 3 check (max_attempts between 1 and 10),
  run_after       timestamptz not null default now(),
  locked_at       timestamptz,
  locked_by       text,
  started_at      timestamptz,
  finished_at     timestamptz,
  error_code      text,
  error_message   text check (char_length(error_message) <= 1000),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint processing_jobs_id_org_unique unique (id, organization_id),
  foreign key (document_id, organization_id)
    references public.documents (id, organization_id) on delete cascade
);
create index processing_jobs_document_idx on public.processing_jobs (document_id);
create index processing_jobs_queue_idx on public.processing_jobs (run_after) where status = 'queued';

-- ----------------------------------------------------------------------------
-- Resultados de extracción (uno por trabajo; conserva el histórico de intentos)
-- ----------------------------------------------------------------------------
create table public.extraction_results (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  job_id          uuid not null unique,
  document_id     uuid not null,
  provider        text not null check (provider in ('rules', 'ollama', 'openai', 'gemini')),
  model           text,
  text_source     text not null check (text_source in ('pdf_text', 'ocr', 'mixed')),
  raw_text        text,
  data            jsonb not null,                   -- campos extraídos (esquema validado)
  evidence        jsonb not null default '{}'::jsonb, -- fragmento original por campo
  duration_ms     integer check (duration_ms >= 0),
  input_tokens    integer check (input_tokens >= 0),
  output_tokens   integer check (output_tokens >= 0),
  cost_eur        numeric(10, 6) not null default 0 check (cost_eur >= 0),
  created_at      timestamptz not null default now(),
  foreign key (job_id, organization_id)
    references public.processing_jobs (id, organization_id) on delete cascade,
  foreign key (document_id, organization_id)
    references public.documents (id, organization_id) on delete cascade
);
create index extraction_results_document_idx on public.extraction_results (document_id);

-- ----------------------------------------------------------------------------
-- Facturas
-- ----------------------------------------------------------------------------
create table public.invoices (
  id                uuid primary key default gen_random_uuid(),
  organization_id   uuid not null references public.organizations (id) on delete cascade,
  document_id       uuid unique,
  supplier_id       uuid,
  category_id       uuid references public.categories (id) on delete set null,
  status            public.invoice_status not null default 'pending_processing',
  payment_status    public.payment_status not null default 'pending',
  paid_at           date,
  invoice_number    text check (char_length(invoice_number) <= 60),
  issue_date        date,
  due_date          date,
  -- Datos tal como figuran en la factura (el proveedor vinculado puede cambiar después).
  supplier_name     text check (char_length(supplier_name) <= 200),
  supplier_tax_id   text check (char_length(supplier_tax_id) <= 20),
  supplier_address  text check (char_length(supplier_address) <= 500),
  supplier_iban     text check (char_length(supplier_iban) <= 34),
  customer_name     text check (char_length(customer_name) <= 200),
  customer_tax_id   text check (char_length(customer_tax_id) <= 20),
  customer_address  text check (char_length(customer_address) <= 500),
  currency          char(3) not null default 'EUR' check (currency ~ '^[A-Z]{3}$'),
  subtotal          numeric(14, 2),  -- base imponible total
  discount_total    numeric(14, 2),
  tax_total         numeric(14, 2),  -- impuestos repercutidos (IVA, IGIC, recargo)
  withholding_total numeric(14, 2),  -- retenciones (IRPF)
  total             numeric(14, 2),
  payment_method    text check (char_length(payment_method) <= 60),
  tags              text[] not null default '{}' check (cardinality(tags) <= 20),
  notes             text check (char_length(notes) <= 5000),
  validated_at      timestamptz,
  validated_by      uuid references auth.users (id) on delete set null,
  created_by        uuid references auth.users (id) on delete set null,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  constraint invoices_id_org_unique unique (id, organization_id),
  constraint invoices_paid_requires_date check (payment_status = 'pending' or paid_at is not null),
  constraint invoices_validated_requires_date check (status <> 'validated' or validated_at is not null),
  foreign key (document_id, organization_id)
    references public.documents (id, organization_id) on delete set null (document_id),
  foreign key (supplier_id, organization_id)
    references public.suppliers (id, organization_id) on delete set null (supplier_id)
);
create index invoices_org_issue_date_idx on public.invoices (organization_id, issue_date desc);
create index invoices_org_status_idx on public.invoices (organization_id, status);
create index invoices_org_payment_due_idx on public.invoices (organization_id, payment_status, due_date);
create index invoices_supplier_number_idx on public.invoices (organization_id, supplier_id, invoice_number);
create index invoices_category_idx on public.invoices (category_id);
create index invoices_tags_idx on public.invoices using gin (tags);
create index invoices_search_trgm_idx on public.invoices
  using gin ((coalesce(invoice_number, '') || ' ' || coalesce(supplier_name, '')) extensions.gin_trgm_ops);

-- Estado de pago efectivo, incluido "vencida" (derivado, nunca desactualizado).
create view public.invoice_payment_view
with (security_invoker = true) as
select
  i.id,
  i.organization_id,
  case
    when i.payment_status = 'paid' then 'paid'
    when i.due_date is not null and i.due_date < current_date then 'overdue'
    else 'pending'
  end as effective_payment_status
from public.invoices i;

create table public.invoice_items (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  invoice_id      uuid not null,
  position        integer not null check (position >= 0),
  description     text not null check (char_length(description) between 1 and 1000),
  quantity        numeric(14, 4),
  unit_price      numeric(14, 4),
  discount_pct    numeric(5, 2) check (discount_pct between 0 and 100),
  tax_rate        numeric(5, 2) check (tax_rate between 0 and 100),
  line_total      numeric(14, 2),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  unique (invoice_id, position),
  foreign key (invoice_id, organization_id)
    references public.invoices (id, organization_id) on delete cascade
);

create table public.invoice_taxes (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  invoice_id      uuid not null,
  kind            text not null check (kind in ('iva', 'igic', 'ipsi', 'recargo_equivalencia', 'irpf')),
  rate            numeric(5, 2) not null check (rate between 0 and 100),
  base            numeric(14, 2) not null,
  amount          numeric(14, 2) not null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  foreign key (invoice_id, organization_id)
    references public.invoices (id, organization_id) on delete cascade
);
create index invoice_taxes_invoice_idx on public.invoice_taxes (invoice_id);

-- ----------------------------------------------------------------------------
-- Alertas de validación (posibles incidencias, nunca "pruebas de fraude")
-- ----------------------------------------------------------------------------
create table public.validation_alerts (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid not null,
  invoice_id      uuid not null,
  code            text not null check (code ~ '^[a-z][a-z0-9_]*$'),
  severity        public.alert_severity not null,
  field           text,
  message         text not null check (char_length(message) <= 500),
  details         jsonb not null default '{}'::jsonb,
  resolved_at     timestamptz,
  resolved_by     uuid references auth.users (id) on delete set null,
  created_at      timestamptz not null default now(),
  foreign key (invoice_id, organization_id)
    references public.invoices (id, organization_id) on delete cascade
);
create index validation_alerts_invoice_idx on public.validation_alerts (invoice_id);
create index validation_alerts_open_idx on public.validation_alerts (organization_id)
  where resolved_at is null;

-- ----------------------------------------------------------------------------
-- Registro de auditoría (solo inserción)
-- ----------------------------------------------------------------------------
create table public.audit_logs (
  id              bigint generated always as identity primary key,
  organization_id uuid references public.organizations (id) on delete cascade,
  actor_id        uuid references auth.users (id) on delete set null,
  action          text not null check (action ~ '^[a-z_]+\.[a-z_]+$'),
  entity_type     text not null check (char_length(entity_type) <= 40),
  entity_id       uuid,
  changes         jsonb not null default '{}'::jsonb,
  created_at      timestamptz not null default now()
);
create index audit_logs_org_created_idx on public.audit_logs (organization_id, created_at desc);
create index audit_logs_entity_idx on public.audit_logs (entity_type, entity_id);

-- ----------------------------------------------------------------------------
-- Triggers de updated_at
-- ----------------------------------------------------------------------------
do $$
declare
  t text;
begin
  foreach t in array array[
    'organizations', 'organization_members', 'profiles', 'user_settings', 'categories',
    'suppliers', 'documents', 'processing_jobs', 'invoices', 'invoice_items', 'invoice_taxes'
  ] loop
    execute format(
      'create trigger set_updated_at before update on public.%I
         for each row execute function private.set_updated_at()', t);
  end loop;
end;
$$;
