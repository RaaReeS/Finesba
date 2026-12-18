-- ============================================================================
-- Fase 13 · Modo demostración
--
-- Cada visitante de la demo recibe una cuenta propia con datos ficticios, en una
-- organización marcada como demo que caduca (se borra entera al vencer). Así la
-- demo queda aislada de las cuentas reales por las mismas reglas (RLS) que
-- separan a cualquier par de cuentas, y nadie ve lo que hacen otros visitantes.
-- ============================================================================

alter table public.organizations
  add column demo_expires_at timestamptz;

-- Una organización demo siempre caduca, y solo las demo caducan.
alter table public.organizations
  add constraint organizations_demo_expires
  check (is_demo = (demo_expires_at is not null));

create index organizations_demo_expiry_idx
  on public.organizations (demo_expires_at) where is_demo;

-- Altas de demo, para limitar su número (en total y por visitante). Del
-- visitante solo se guarda un resumen (hash) de su IP con una clave del
-- servidor: no se puede recuperar la IP. Se borra a las 48 horas.
create table public.demo_signups (
  id          bigint generated always as identity primary key,
  client_hash text not null,
  created_at  timestamptz not null default now()
);

create index demo_signups_created_idx on public.demo_signups (created_at);
create index demo_signups_client_idx on public.demo_signups (client_hash, created_at);

-- Solo el servidor (conexión privilegiada) la usa: RLS sin políticas = nadie más.
alter table public.demo_signups enable row level security;
