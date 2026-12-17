-- ============================================================================
-- Finesba · Almacenamiento de documentos
--
-- Bucket privado: los archivos nunca son públicos. La API los sube y genera
-- URLs firmadas de corta duración. Ruta: <organization_id>/<uuid>.<ext>
-- ============================================================================

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'documents',
  'documents',
  false,
  15728640, -- 15 MiB
  array['application/pdf', 'image/jpeg', 'image/png']
)
on conflict (id) do update
  set public = excluded.public,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;

-- Defensa en profundidad: aunque el navegador no accede a Storage directamente,
-- un usuario autenticado solo podría leer objetos de sus organizaciones.
-- Subidas y borrados se hacen exclusivamente desde la API.
create policy "Miembros leen documentos de su organización" on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documents'
    and (storage.foldername(name))[1] in (select id::text from private.user_org_ids() as id)
  );
