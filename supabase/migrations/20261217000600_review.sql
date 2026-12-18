-- ============================================================================
-- Fase 6: revisión y confirmación de facturas
-- ============================================================================

-- Un borrador puede tener líneas de impuesto incompletas: la factura imprime la
-- cuota y el tipo, pero no la base de esa línea. El extractor no la inventa, así
-- que se guarda vacía y la persona que revisa la completa. La API exige base,
-- tipo y cuota antes de confirmar (no se puede expresar como CHECK porque el
-- estado vive en la tabla invoices).
alter table public.invoice_taxes alter column base drop not null;
alter table public.invoice_taxes alter column rate drop not null;

-- 'ipsi' ya estaba admitido; se documenta el orden de las líneas para la revisión.
alter table public.invoice_taxes add column position integer not null default 0
  check (position >= 0);
