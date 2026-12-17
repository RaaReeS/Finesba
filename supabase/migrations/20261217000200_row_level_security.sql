-- ============================================================================
-- Finesba · Row Level Security
--
-- Segunda barrera de aislamiento (la primera es la autorización en la API).
-- La API ejecuta cada petición con el rol "authenticated" y los claims del JWT
-- del usuario, de modo que estas políticas se aplican también a sus consultas.
--
-- Matriz de permisos por rol dentro de una organización:
--   viewer -> lectura
--   member -> lectura + escritura de datos de negocio
--   admin  -> member + gestión de la organización
--   owner  -> admin + eliminar la organización
-- ============================================================================

-- Las funciones auxiliares son SECURITY DEFINER para poder leer
-- organization_members sin provocar recursión de políticas. Son STABLE y se
-- invocan como (select ...) para que PostgreSQL las evalúe una vez por consulta.
create function private.user_org_ids()
returns setof uuid
language sql
stable
security definer
set search_path = ''
as $$
  select organization_id
  from public.organization_members
  where user_id = (select auth.uid());
$$;

create function private.has_org_role(org_id uuid, roles public.org_role[])
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select exists (
    select 1
    from public.organization_members
    where organization_id = org_id
      and user_id = (select auth.uid())
      and role = any (roles)
  );
$$;

create function private.can_write(org_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select private.has_org_role(org_id, array['owner', 'admin', 'member']::public.org_role[]);
$$;

revoke all on function private.user_org_ids() from public;
revoke all on function private.has_org_role(uuid, public.org_role[]) from public;
revoke all on function private.can_write(uuid) from public;
grant usage on schema private to authenticated;
grant execute on function private.user_org_ids() to authenticated;
grant execute on function private.has_org_role(uuid, public.org_role[]) to authenticated;
grant execute on function private.can_write(uuid) to authenticated;

-- El rol anónimo no tiene nada que hacer con estas tablas.
revoke all on all tables in schema public from anon;
revoke all on all sequences in schema public from anon;

-- Habilitar RLS en todas las tablas (sin política = sin acceso).
alter table public.organizations        enable row level security;
alter table public.organization_members enable row level security;
alter table public.profiles             enable row level security;
alter table public.user_settings        enable row level security;
alter table public.categories           enable row level security;
alter table public.suppliers            enable row level security;
alter table public.documents            enable row level security;
alter table public.processing_jobs      enable row level security;
alter table public.extraction_results   enable row level security;
alter table public.invoices             enable row level security;
alter table public.invoice_items        enable row level security;
alter table public.invoice_taxes        enable row level security;
alter table public.validation_alerts    enable row level security;
alter table public.audit_logs           enable row level security;

-- ----------------------------------------------------------------------------
-- Organizaciones y miembros
-- ----------------------------------------------------------------------------
create policy "Miembros ven su organización" on public.organizations
  for select to authenticated
  using (id in (select private.user_org_ids()));

create policy "Owner y admin editan la organización" on public.organizations
  for update to authenticated
  using (private.has_org_role(id, array['owner', 'admin']::public.org_role[]))
  with check (private.has_org_role(id, array['owner', 'admin']::public.org_role[]));

create policy "Solo el owner elimina la organización" on public.organizations
  for delete to authenticated
  using (private.has_org_role(id, array['owner']::public.org_role[]));
-- La creación de organizaciones se hace mediante funciones de servidor, no directamente.

create policy "Miembros ven a los miembros de su organización" on public.organization_members
  for select to authenticated
  using (organization_id in (select private.user_org_ids()));

-- Un admin no puede otorgar (ni otorgarse) el rol owner, ni modificar o expulsar
-- a un owner: evita la escalada de privilegios.
create policy "Owner y admin gestionan miembros" on public.organization_members
  for all to authenticated
  using (
    private.has_org_role(organization_id, array['owner', 'admin']::public.org_role[])
    and (role <> 'owner' or private.has_org_role(organization_id, array['owner']::public.org_role[]))
  )
  with check (
    private.has_org_role(organization_id, array['owner', 'admin']::public.org_role[])
    and (role <> 'owner' or private.has_org_role(organization_id, array['owner']::public.org_role[]))
  );

-- ----------------------------------------------------------------------------
-- Datos personales: cada usuario solo ve y edita los suyos
-- ----------------------------------------------------------------------------
create policy "Perfil propio: lectura" on public.profiles
  for select to authenticated using (id = (select auth.uid()));

create policy "Perfil propio: edición" on public.profiles
  for update to authenticated
  using (id = (select auth.uid()))
  with check (
    id = (select auth.uid())
    and (default_organization_id is null
         or default_organization_id in (select private.user_org_ids()))
  );

create policy "Preferencias propias: lectura" on public.user_settings
  for select to authenticated using (user_id = (select auth.uid()));

create policy "Preferencias propias: edición" on public.user_settings
  for update to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- ----------------------------------------------------------------------------
-- Categorías: las del sistema son visibles para todos y no editables
-- ----------------------------------------------------------------------------
create policy "Categorías visibles" on public.categories
  for select to authenticated
  using (organization_id is null or organization_id in (select private.user_org_ids()));

create policy "Categorías propias: alta" on public.categories
  for insert to authenticated
  with check (organization_id is not null and private.can_write(organization_id));

create policy "Categorías propias: edición" on public.categories
  for update to authenticated
  using (organization_id is not null and private.can_write(organization_id))
  with check (organization_id is not null and private.can_write(organization_id));

create policy "Categorías propias: baja" on public.categories
  for delete to authenticated
  using (organization_id is not null and private.can_write(organization_id));

-- ----------------------------------------------------------------------------
-- Datos de negocio: lectura para miembros, escritura para member o superior
-- ----------------------------------------------------------------------------
do $$
declare
  t text;
begin
  foreach t in array array[
    'suppliers', 'documents', 'processing_jobs', 'extraction_results',
    'invoices', 'invoice_items', 'invoice_taxes', 'validation_alerts'
  ] loop
    execute format(
      'create policy "Miembros leen" on public.%I for select to authenticated
         using (organization_id in (select private.user_org_ids()))', t);
    execute format(
      'create policy "Editores crean" on public.%I for insert to authenticated
         with check (private.can_write(organization_id))', t);
    execute format(
      'create policy "Editores modifican" on public.%I for update to authenticated
         using (private.can_write(organization_id))
         with check (private.can_write(organization_id))', t);
    execute format(
      'create policy "Editores eliminan" on public.%I for delete to authenticated
         using (private.can_write(organization_id))', t);
  end loop;
end;
$$;

-- ----------------------------------------------------------------------------
-- Auditoría: inserción y lectura; nunca modificación ni borrado
-- ----------------------------------------------------------------------------
create policy "Miembros leen la auditoría de su organización" on public.audit_logs
  for select to authenticated
  using (
    organization_id in (select private.user_org_ids())
    or (organization_id is null and actor_id = (select auth.uid()))
  );

create policy "Usuarios registran sus propias acciones" on public.audit_logs
  for insert to authenticated
  with check (
    actor_id = (select auth.uid())
    and (organization_id is null or organization_id in (select private.user_org_ids()))
  );

revoke update, delete, truncate on public.audit_logs from authenticated;
