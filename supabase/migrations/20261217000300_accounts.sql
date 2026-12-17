-- ============================================================================
-- Finesba · Alta y baja de cuentas
-- ============================================================================

-- Al registrarse un usuario (fila nueva en auth.users) se crean, en la misma
-- transacción, su perfil, sus preferencias y una organización personal de la
-- que es owner. Si algo falla, el registro completo se revierte.
create function private.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_full_name text := nullif(trim(left(new.raw_user_meta_data ->> 'full_name', 120)), '');
  v_org_id uuid;
begin
  insert into public.organizations (name, is_personal, created_by)
  values (coalesce(v_full_name, split_part(new.email, '@', 1), 'Mi organización'), true, new.id)
  returning id into v_org_id;

  insert into public.organization_members (organization_id, user_id, role)
  values (v_org_id, new.id, 'owner');

  insert into public.profiles (id, full_name, default_organization_id)
  values (new.id, v_full_name, v_org_id);

  insert into public.user_settings (user_id) values (new.id);

  insert into public.audit_logs (organization_id, actor_id, action, entity_type, entity_id)
  values (v_org_id, new.id, 'account.created', 'user', new.id);

  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function private.handle_new_user();

-- Eliminación de cuenta (derecho de supresión, RGPD art. 17).
-- Borra las organizaciones en las que el usuario es el único miembro (y, en
-- cascada, todas sus facturas, documentos, proveedores, etc.) y después el
-- usuario. Si es el único owner de una organización compartida, se niega:
-- antes debe transferir la propiedad, para no dejar a otros sin acceso.
-- Devuelve los IDs de las organizaciones eliminadas para que la API borre sus
-- archivos de Storage (Storage no permite borrar objetos mediante SQL).
-- Solo la invoca la API con su conexión privilegiada: no se concede a usuarios.
create function private.delete_user_account(p_user_id uuid)
returns setof uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_deleted uuid[];
begin
  if exists (
    select 1
    from public.organization_members m
    where m.user_id = p_user_id
      and m.role = 'owner'
      and exists (select 1 from public.organization_members o
                  where o.organization_id = m.organization_id and o.user_id <> p_user_id)
      and not exists (select 1 from public.organization_members o
                      where o.organization_id = m.organization_id
                        and o.user_id <> p_user_id and o.role = 'owner')
  ) then
    raise exception 'sole_owner_of_shared_organization' using errcode = 'P0001';
  end if;

  with solo as (
    select m.organization_id
    from public.organization_members m
    where m.user_id = p_user_id
      and not exists (select 1 from public.organization_members o
                      where o.organization_id = m.organization_id and o.user_id <> p_user_id)
  ), deleted as (
    delete from public.organizations org using solo
    where org.id = solo.organization_id
    returning org.id
  )
  select coalesce(array_agg(id), '{}') into v_deleted from deleted;

  delete from auth.users where id = p_user_id;

  insert into public.audit_logs (organization_id, actor_id, action, entity_type, entity_id, changes)
  values (null, null, 'account.deleted', 'user', p_user_id,
          jsonb_build_object('organizations_deleted', cardinality(v_deleted)));

  return query select unnest(v_deleted);
end;
$$;

revoke all on function private.handle_new_user() from public;
revoke all on function private.delete_user_account(uuid) from public;
