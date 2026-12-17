-- ============================================================================
-- Fase 5: procesamiento de documentos
-- ============================================================================

-- Como mucho un trabajo activo (en cola o en curso) por documento. Evita que dos
-- peticiones de "reprocesar" simultáneas encolen el mismo documento dos veces:
-- la base de datos lo garantiza aunque la comprobación de la API llegue tarde.
create unique index processing_jobs_one_active_idx
  on public.processing_jobs (document_id)
  where status in ('queued', 'running');
