-- Categorías de gasto del sistema (organization_id NULL: comunes a todos los usuarios).
-- Cada organización puede crear además sus propias categorías.
insert into public.categories (organization_id, name, slug, color) values
  (null, 'Tecnología',              'tecnologia',              '#2f5bea'),
  (null, 'Transporte',              'transporte',              '#0ea5e9'),
  (null, 'Alimentación',            'alimentacion',            '#16a34a'),
  (null, 'Material de oficina',     'material-oficina',        '#64748b'),
  (null, 'Marketing',               'marketing',               '#db2777'),
  (null, 'Suministros',             'suministros',             '#f59e0b'),
  (null, 'Alquiler',                'alquiler',                '#7c3aed'),
  (null, 'Telecomunicaciones',      'telecomunicaciones',      '#0891b2'),
  (null, 'Servicios profesionales', 'servicios-profesionales', '#4f46e5'),
  (null, 'Mantenimiento',           'mantenimiento',           '#ea580c'),
  (null, 'Seguros',                 'seguros',                 '#0d9488'),
  (null, 'Otros',                   'otros',                   '#94a3b8')
on conflict (organization_id, slug) do nothing;
