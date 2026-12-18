-- ============================================================================
-- Fase 11 · Asistente: registro mínimo de cada pregunta para el control de uso
-- y de coste. No se guarda el texto de la pregunta ni la respuesta (minimización):
-- solo qué función respondió, con qué se interpretó y lo que costó.
-- ============================================================================

create table public.assistant_queries (
  id              uuid primary key default gen_random_uuid(),
  organization_id uuid not null references public.organizations (id) on delete cascade,
  user_id         uuid not null references auth.users (id) on delete cascade,
  tool            text not null check (tool in (
                    'spend', 'pending_payments', 'due_soon', 'top_suppliers',
                    'vat', 'spend_change', 'needs_review', 'none')),
  -- Con qué se interpretó la pregunta (las cifras las calcula siempre Finesba).
  engine          text not null check (engine in ('rules', 'ollama', 'openai', 'gemini')),
  fallback_reason text check (fallback_reason in (
                    'not_configured', 'no_consent', 'budget', 'daily_limit',
                    'unavailable', 'rejected', 'invalid_output')),
  input_tokens    integer check (input_tokens >= 0),
  output_tokens   integer check (output_tokens >= 0),
  cost_eur        numeric(10, 6) not null default 0 check (cost_eur >= 0),
  created_at      timestamptz not null default now()
);

create index assistant_queries_org_created_idx
  on public.assistant_queries (organization_id, created_at);

alter table public.assistant_queries enable row level security;

create policy "Miembros leen" on public.assistant_queries for select to authenticated
  using (organization_id in (select private.user_org_ids()));

-- Cualquier miembro (también los lectores) puede preguntar: es una lectura.
create policy "Usuarios registran sus preguntas" on public.assistant_queries
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and organization_id in (select private.user_org_ids())
  );
