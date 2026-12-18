# Fase 6 · Revisión, validaciones y confirmación: cómo funciona

## Recorrido de una revisión

1. El worker (Fase 5) guarda los datos leídos, sus líneas de impuestos y **las alertas** calculadas: la factura queda «Pendiente de revisión».
2. La persona pulsa «Revisar» en el historial (o «Empezar a revisar» en el panel) y llega a `/facturas/[id]/revisar`.
3. La página pide al API el detalle (`GET /v1/invoices/{id}`): datos actuales, la extracción con la evidencia de cada campo, las alertas **recalculadas en ese momento** y los permisos.
4. A la izquierda, el visor muestra cada página como imagen JPEG (`/api/documentos/{id}/paginas/{n}` → `GET /v1/documents/{id}/pages/{n}`). A la derecha, el formulario.
5. Cada vez que la persona deja de escribir 600 ms, una server action envía el borrador a `POST /v1/invoices/{id}/check`, que devuelve las alertas **sin guardar nada**.
6. «Guardar borrador» (`PUT`) guarda sin confirmar. «Confirmar factura» (`POST …/validate`) guarda, vincula el proveedor y deja la factura confirmada. Desde ese momento cuenta en los datos y ya no se puede editar sin reabrirla.

```
Navegador ──(server action / route handler, con la sesión en cookie httpOnly)──▶ Next.js ──Bearer JWT──▶ FastAPI ──RLS──▶ PostgreSQL
                                                                                                        └─▶ Storage (página → PyMuPDF/Pillow → JPEG → caché LRU)
```

## Archivos principales

| Archivo | Qué hace |
|---|---|
| `apps/api/app/domain/validation.py` | Comprobaciones puras (sin base de datos): reciben valores y contexto y devuelven `Alert(code, severity, message, field, details)`. |
| `apps/api/app/domain/money.py` → `parse_user_amount` | Convierte lo que escribe una persona («1.234,56», «1234,56», «1,234.56») en `Decimal`. Rechaza lo ambiguo y los importes con más de dos decimales. |
| `apps/api/app/schemas/invoices.py` | Esquemas Pydantic de entrada y salida. Los importes salen como texto `"1234.56"`, nunca como `float`. |
| `apps/api/app/services/invoices.py` | Detalle, comprobación, guardado, confirmación y reapertura. Incluye el bloqueo optimista, la búsqueda de duplicados y la vinculación del proveedor. |
| `apps/api/app/pipeline/render.py` | Genera la imagen de cada página e incluye `PageCache`, una caché LRU en memoria protegida con un *lock*. |
| `supabase/migrations/20261217000600_review.sql` | `invoice_taxes.base` y `rate` pasan a admitir `null` (una línea leída sin base), y se añade `position` para mantener el orden. |
| `apps/web/src/app/(app)/facturas/[id]/revisar/` | La página (componente de servidor) y las server actions, que traducen los errores del API en errores por campo. |
| `apps/web/src/components/invoices/review-screen.tsx` | La pantalla: estado del borrador, comprobación en vivo, alertas, formulario, confirmación y reapertura. |
| `apps/web/src/components/invoices/field-origin.tsx` | Indica el origen de cada campo: «Leído» (con el fragmento exacto y la página), «Editado», «Añadido a mano» o «No encontrado». |
| `apps/web/src/lib/invoices/form.ts` | Utilidades del formulario. Solo cambian el separador decimal para mostrar los importes; no hacen cálculos. |

## Las comprobaciones

| Gravedad | Efecto | Ejemplos |
|---|---|---|
| **error** | Impide confirmar (422) | Falta el proveedor, la fecha o el total; retención negativa; línea de impuesto incompleta |
| **warning** | Hay que marcar «He revisado los avisos» (409 si no) | Base + impuestos − retención ≠ total; cuota ≠ base × tipo; NIF/CIF o IBAN no válidos; fecha futura; vencimiento anterior a la emisión; posible duplicado; **el IBAN del proveedor ha cambiado** |
| **info** | Solo informa | Vencida, total negativo (abono), moneda extranjera, tipo de IVA o de recargo poco habitual |

- Todas las cuentas usan `Decimal`, con una tolerancia de 0,01 € para el redondeo por línea.
- Las sugerencias se construyen con lo que ya hay en la factura: «Usar 145,20» es la suma de base + impuestos − retención, y la base sugerida para una línea es la base imponible cuando solo hay una línea de ese tipo. Nunca se aplican solas: la persona pulsa el botón.
- La alerta de cambio de IBAN solo incluye los **4 últimos dígitos** del IBAN conocido, para no mostrar el número completo.

## Decisiones

- **El servidor es la única fuente de verdad para las comprobaciones.** La web no suma importes. La comprobación en vivo llama a `/check` con un *debounce*, así que solo hay una implementación (Python + `Decimal`) y no puede haber diferencias de redondeo entre el navegador y el servidor.
- **Imágenes en lugar de pdf.js o de un `<iframe>`.** La aplicación prohíbe que la incrusten en marcos (`X-Frame-Options: DENY`), los móviles no muestran PDF incrustados y pdf.js añade mucho peso. Una imagen por página funciona en todas partes. Se genera en un hilo (`asyncio.to_thread`) y se guarda en una caché LRU. **El acceso se comprueba antes de consultar la caché**, así que la caché no permite saltarse la autorización.
- **Bloqueo optimista con `updated_at`.** Cada escritura envía `expected_updated_at`. Si otra persona (u otra pestaña) ha cambiado la factura, el API responde 409 `invoice_modified` y la web ofrece recargar, en lugar de sobrescribir los cambios sin avisar.
- **Los avisos se reconocen de forma explícita y queda constancia.** La auditoría `invoice.validated` guarda qué campos se editaron respecto a lo leído (incluido el desglose de impuestos) y qué avisos se reconocieron. Las alertas se guardan como resueltas por esa persona.
- **Vinculación del proveedor.** Se busca por NIF normalizado (columna generada `normalized_tax_id`) o, si no hay NIF, por nombre. Si no existe, se crea. El IBAN y la categoría por defecto solo se rellenan si estaban vacíos: **un IBAN conocido nunca se sobrescribe**. El cambio se avisa, porque es la señal típica del fraude del cambio de cuenta.
- **Errores de formato sin eco del valor.** Si un importe no es válido, el mensaje es fijo («Como máximo dos decimales.») y no repite lo enviado, para que el contenido del documento no acabe en mensajes o logs.
- **Permisos.** `can_edit` combina el estado (pendiente o fallida) con el permiso de escritura (`private.can_write`, el mismo que usa RLS). Una persona con rol *viewer* ve la factura en solo lectura.
- **El panel deja de estar vacío, pero sin inventar nada.** Muestra los recuentos reales por estado y dice claramente que los gráficos llegarán en la Fase 8.

## Problemas encontrados

- **Alertas obsoletas tras aplicar una sugerencia** (lo detectó el E2E). La comprobación en vivo solo se lanzaba si había cambios sin guardar. Al pulsar «Usar 145,20», el borrador volvía a ser igual al guardado y la alerta se quedaba en pantalla. Solución: recordar para qué borrador son las alertas que se muestran y volver a comprobar siempre que el borrador sea distinto.
- **404 frente a streaming.** Con Partial Prerendering, la respuesta ya ha empezado (código 200) cuando el servidor descubre que la factura no es de quien la pide. `notFound()` muestra entonces la página de «no existe», pero el código HTTP sigue siendo 200. El test comprueba el contenido. Las imágenes de página, que no van por streaming, sí devuelven 404.
- **Carrera con la hidratación en el E2E.** Si el test elegía el archivo antes de que React enganchara el `onChange`, el cambio se perdía y repetirlo con el mismo archivo tampoco lo recuperaba. Ahora el test espera a que el input esté hidratado.
- **Tests de integración inestables con el worker en marcha.** El worker real procesaba la cola que los tests querían procesar ellos mismos. No era un fallo del código: el README indica que hay que ejecutar `pytest` sin el worker.
- `Field(max_length=…)` sobre un `Optional` anotado fallaba en Pydantic. Se sustituyó por un validador propio (`_limited`) que además normaliza los espacios.

## Preguntas típicas de entrevista

- **¿Por qué no validas en el frontend?** Lo hago para la experiencia (formato y campos obligatorios), pero la regla de negocio vive en un único sitio, el API, con `Decimal`. El navegador no es de confianza y duplicar la lógica en TypeScript con `number` (coma flotante) acabaría dando resultados distintos.
- **¿Cómo evitas que dos personas se pisen?** Con bloqueo optimista. Cada escritura lleva la versión (`updated_at`) que vio la persona. El servidor bloquea la fila (`SELECT … FOR UPDATE`), compara y responde 409 si no coincide.
- **¿La caché de imágenes no filtra documentos entre usuarios?** No: primero se comprueba con RLS que el documento es visible para quien lo pide y solo después se mira la caché. La clave incluye la ruta de Storage, que es única por organización.
- **¿Qué pasa si la extracción se equivoca?** Nada cuenta hasta que una persona lo confirma. Cada dato indica su origen y, si se ha editado, el valor original. Las comprobaciones señalan descuadres, pero no los corrigen solas.
- **¿Por qué los importes viajan como texto?** JSON solo tiene números de coma flotante. `"145.20"` como texto conserva exactamente el valor decimal, y Pydantic lo convierte a `Decimal`.
