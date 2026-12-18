# Fase 7 · Tabla de facturas, proveedores y categorías: cómo funciona

## Recorrido

1. `/facturas` lee los filtros de la URL (`?q=…&estado=…&pago=…&categoria=…&proveedor=…&etiqueta=…&desde=…&hasta=…&min=…&max=…&orden=…&pagina=…`). Los valida con `parseListState` y descarta lo que no reconoce, sin dar error.
2. El componente de servidor convierte ese estado en la consulta del API (`toApiQuery`) y pide en paralelo el listado, las categorías, las etiquetas en uso y el rol (`Promise.all`).
3. La barra de filtros (cliente) no guarda estado propio: cada cambio hace `router.replace(nueva URL)` dentro de una transición, el servidor vuelve a pintar y aparece un indicador mientras tanto. La búsqueda espera 350 ms a que se deje de escribir.
4. La tabla (cliente) gestiona solo la selección. Las acciones en lote llaman a una server action, que valida con zod, llama a `POST /v1/invoices/bulk` y ejecuta `refresh()`. El aviso dice cuántas facturas se han cambiado y cuántas no, y por qué.
5. Cada fila tiene un menú con estas opciones: revisar, abrir o descargar el original (URL firmada creada en el momento del clic) y eliminar. Eliminar pide confirmación y no aparece en las facturas confirmadas.
6. En la revisión, el bloque «Organización y pago» guarda etiquetas, notas, pago y (si la factura está confirmada) categoría con `PATCH /v1/invoices/{id}/details`, sin tocar el borrador fiscal. El historial es un componente de servidor que se actualiza con `refresh()` tras cada cambio.

```
URL (fuente de verdad) ──▶ page.tsx (servidor) ──▶ GET /v1/invoices?… ──▶ SQL con filtros, orden estable y LIMIT/OFFSET
        ▲                                                        └─ subconsulta: alertas abiertas por factura
        └── InvoiceFilters (cliente): router.replace(listHref(estado, cambios))
```

## Archivos principales

| Archivo | Qué hace |
|---|---|
| `apps/api/app/services/invoice_management.py` | Listado con filtros y orden, etiquetas en uso, detalles (etiquetas, notas, pago, categoría), acciones en lote e historial legible a partir de `audit_logs`. |
| `apps/api/app/services/suppliers.py` | CRUD de proveedores con estadísticas calculadas en SQL: nº de facturas, confirmadas, total confirmado en euros y última fecha. |
| `apps/api/app/services/categories.py` | Categorías propias: alta (slug único y estable), cambio de nombre o color y borrado. Las comunes son de solo lectura. |
| `apps/api/app/schemas/management.py` | Validación de entrada: etiquetas normalizadas (minúsculas, sin duplicados, máx. 20), notas multilínea, IBAN, correo, color `#rrggbb` y acciones en lote coherentes (p. ej. `mark_paid` exige `paid_at`). |
| `apps/api/app/domain/dates.py` | `local_today()`: la fecha de hoy en Europe/Madrid. Se usa para decidir si una factura está «vencida» y para rechazar pagos futuros. |
| `supabase/migrations/20261218000700_management.sql` | Índices: nombre de categoría único por organización sin distinguir mayúsculas, búsqueda de proveedores por nombre y listado por fecha de subida. |
| `apps/web/src/lib/invoices/query.ts` | URL ↔ estado ↔ consulta del API. Funciones puras, compartidas por servidor y cliente. |
| `apps/web/src/components/invoices/invoice-filters.tsx`, `invoice-table.tsx`, `invoice-row-actions.tsx` | Barra de filtros, tabla con selección y barra de acciones en lote, y menú de cada fila. |
| `apps/web/src/components/invoices/invoice-details.tsx`, `invoice-history.tsx` | Bloque «Organización y pago» e historial de la revisión. |
| `apps/web/src/app/(app)/proveedores/`, `components/catalog/` | Listado, ficha, alta (panel lateral), edición y baja de proveedores; gestor de categorías. |

## Decisiones

- **La URL es el estado.** Un filtro se puede compartir, recargar o deshacer con «Atrás». El servidor valida la URL y el API vuelve a validarlo todo (defensa en profundidad): un parámetro manipulado se ignora o devuelve 422, nunca un 500.
- **Paginación por desplazamiento (`LIMIT/OFFSET`) con orden estable.** El orden siempre termina en `id`, y los valores nulos van al final en ambos sentidos. Para el volumen de una pyme es suficiente y permite «página N de M». Con cientos de miles de filas convendría paginar por cursor (*keyset*).
- **Estado de pago efectivo calculado, no almacenado.** En la base de datos solo hay `pending` o `paid`. «Vencida» se calcula al consultar (sin pagar y con vencimiento anterior a hoy en España), así que no hace falta una tarea nocturna que lo actualice.
- **El pago solo se registra en facturas confirmadas.** Una factura sin confirmar puede tener mal el total o el vencimiento. En lote, las que no cumplen se saltan y se cuentan (`skipped`), en lugar de fallar la petición entera.
- **Detalles separados del borrador fiscal.** Etiquetar o marcar como pagada no debe reabrir una factura confirmada ni pisar lo que se está escribiendo. Por eso hay un endpoint propio (`PATCH …/details`) que solo cambia los campos enviados (`model_fields_set`) y usa el mismo control de concurrencia (`expected_updated_at`).
- **Auditoría sin datos sensibles.** El historial guarda qué campos cambiaron, pero nunca el texto de las notas ni el IBAN completo (`supplier.iban_changed` solo registra que cambió). El autor aparece como «Tú», «Otro miembro» o «Finesba», porque los perfiles de otras personas no son visibles (RLS).
- **Totales de proveedor solo en euros.** Sumar monedas distintas sin un tipo de cambio fiable daría una cifra falsa. Si un proveedor tiene facturas en otras monedas, se avisa.
- **Borrar un proveedor no borra sus facturas.** `supplier_id` pasa a `null` y la factura conserva el nombre y el NIF impresos. Si se vuelve a confirmar una factura suya, el proveedor se crea de nuevo.
- **Las constantes compartidas viven en módulos normales.** Un componente de servidor que importa un valor (no un componente) de un archivo `"use client"` recibe una *referencia de cliente*, no el valor. Por eso `SUPPLIER_SORTS` está en `lib/catalog/query.ts`.

## Problemas encontrados

- **`SUPPLIER_SORTS.some is not a function` en producción.** Ver la última decisión. El error solo aparecía con `next build` + `next start`, no en desarrollo. Lo detectó la prueba E2E.
- **La compilación antigua en las pruebas E2E.** Playwright arranca `next start`, que sirve el último `next build`. Hay que compilar antes de ejecutar las pruebas.
- **Validación nativa del navegador.** Con `type="email"` o `max={hoy}`, el navegador bloquea el envío antes de llegar al API. Las pruebas E2E del error del servidor usan valores que el navegador acepta y el API no (`a@b`); la fecha de pago futura se prueba en integración.

## Preguntas típicas de entrevista

- **¿Por qué guardar los filtros en la URL y no en el estado de React?** Para poder compartirlos, recargar sin perderlos y navegar con «Atrás»; además, el componente de servidor los recibe directamente y no hace falta sincronizar nada.
- **¿Cómo evitas que el orden de la paginación sea inestable?** Con un criterio de desempate único (`id`) al final del `ORDER BY` y `NULLS LAST` explícito. Sin desempate, dos filas con la misma fecha pueden cambiar de página entre peticiones.
- **¿Cómo escapas la búsqueda con `ILIKE`?** `%`, `_` y `\` se escapan (`_escape_like`) y el valor va como parámetro enlazado, nunca concatenado: no hay inyección SQL y «50%» busca literalmente «50%».
- **¿Qué pasa si dos personas editan la misma factura a la vez?** La segunda recibe un 409 `invoice_modified`, porque su `expected_updated_at` ya no coincide (bloqueo optimista con `SELECT … FOR UPDATE`) y la interfaz le ofrece recargar.
- **¿Por qué el lote devuelve `updated` y `skipped` en vez de fallar?** Porque una selección mezclada es normal (unas confirmadas, otras no). Fallar todo obligaría a la persona a averiguar cuál sobra; así se aplica lo posible y se explica el resto.
