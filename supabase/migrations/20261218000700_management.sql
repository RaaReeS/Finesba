-- Fase 7: gestión de facturas, proveedores y categorías.

-- Una organización no puede tener dos categorías con el mismo nombre (sin
-- distinguir mayúsculas). Las del sistema tienen organization_id null.
create unique index categories_org_name_idx
  on public.categories (organization_id, lower(name)) nulls not distinct;

-- Listado de proveedores ordenado por nombre.
create index suppliers_org_name_idx on public.suppliers (organization_id, lower(name));

-- Listado de facturas por fecha de subida (orden por defecto) y por vencimiento.
create index invoices_org_created_idx on public.invoices (organization_id, created_at desc);
