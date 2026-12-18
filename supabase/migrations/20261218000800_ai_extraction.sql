-- ============================================================================
-- Fase 10 · Extracción con IA opcional (Ollama, OpenAI, Gemini)
--
-- Cada resultado de extracción guarda, además del proveedor que lo produjo:
--   requested_provider  el que eligió la persona (puede no coincidir si falló)
--   fallback_reason     por qué se leyó con reglas en su lugar
-- Los tokens y el coste (cost_eur) ya existían desde el esquema inicial.
-- ============================================================================

alter table public.extraction_results
  add column requested_provider text
    check (requested_provider in ('rules', 'ollama', 'openai', 'gemini')),
  add column fallback_reason text
    check (fallback_reason in (
      'not_configured',   -- el servidor ya no tiene ese proveedor
      'no_consent',       -- proveedor externo sin consentimiento
      'budget',           -- se alcanzó el límite de gasto mensual
      'daily_limit',      -- se alcanzó el máximo de documentos al día
      'unavailable',      -- error temporal tras los reintentos
      'rejected',         -- el proveedor rechazó la petición
      'invalid_output'    -- la respuesta no era el JSON esperado
    )),
  add constraint extraction_fallback_is_rules
    check (fallback_reason is null or provider = 'rules');

-- Gasto y uso del mes por organización (límite de presupuesto).
create index extraction_results_org_month_idx
  on public.extraction_results (organization_id, created_at)
  where provider <> 'rules';
