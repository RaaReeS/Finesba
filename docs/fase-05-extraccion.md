# Fase 5 · Texto, OCR y extracción por reglas: cómo funciona

## Recorrido de un documento

```mermaid
sequenceDiagram
    participant Q as processing_jobs (PostgreSQL)
    participant K as Worker (python -m app.worker)
    participant S as Supabase Storage
    participant T as Texto (PyMuPDF / Tesseract)
    participant X as Extractor por reglas
    K->>Q: UPDATE … WHERE id = (SELECT … FOR UPDATE SKIP LOCKED) → "running"
    K->>Q: factura → "processing"
    K->>S: Descarga el archivo
    K->>T: (en un hilo, con tiempo máximo)
    alt Página de PDF con ≥ 25 caracteres
        T->>T: Palabras con coordenadas → líneas visuales (columnas con 2 espacios)
    else Página escaneada o imagen
        T->>T: Escala de grises, enderezado EXIF, ampliación, contraste → Tesseract (spa)
    end
    T->>X: Líneas numeradas por página
    X->>X: Campos + evidencia (página, línea) de cada uno
    X->>X: enforce_evidence: la línea existe y contiene el valor
    K->>Q: extraction_results + borrador de la factura + invoice_taxes + auditoría
    K->>Q: trabajo "succeeded", factura "needs_review"
```

Si algo falla:

| Tipo de fallo | Ejemplos | Qué pasa |
|---|---|---|
| **Permanente** | PDF sin texto ni OCR posible, imagen en blanco, servidor sin Tesseract | Trabajo y factura en `failed` con un mensaje para el usuario. No se reintenta solo: el usuario puede pulsar «Volver a procesar». |
| **Temporal** | Storage o la base de datos caídos, tiempo agotado | El trabajo vuelve a la cola con espera creciente (30 s, 60 s, 120 s…) hasta `max_attempts` (3). |
| **Worker muerto a mitad** | Reinicio, falta de memoria | El trabajo queda `running`. Cada minuto, cualquier worker devuelve a la cola los que llevan más de 15 min bloqueados. |

## Archivos principales

| Capa | Archivo | Qué hace |
|---|---|---|
| API | `app/domain/money.py` | Importes en formato español e inglés → `Decimal` (nunca `float`) |
| API | `app/domain/dates.py` | Fechas `dd/mm/aaaa`, `dd-mm-aa`, ISO y «5 de octubre de 2026» |
| API | `app/domain/tax_ids.py` | NIF, NIE y CIF con su carácter de control |
| API | `app/domain/iban.py` | IBAN con el cálculo módulo 97 |
| API | `app/pipeline/text.py` | Texto del PDF con posiciones, OCR con Tesseract, límites de páginas |
| API | `app/extraction/schema.py` | Esquema estricto del resultado y `enforce_evidence` |
| API | `app/extraction/rules.py` | Extractor por reglas (etiquetas, posiciones, checksums) |
| API | `app/extraction/evaluation.py` | Métricas por campo sobre el dataset e informe Markdown |
| API | `app/services/processing.py` | Reserva, proceso, reintentos y recuperación de trabajos |
| API | `app/worker.py` | Bucle del worker y parada limpia |
| Datos | `datasets/generate.py` | 34 facturas ficticias y su resultado esperado |
| Web | `src/components/documents/upload-history.tsx` | Resumen de los datos leídos y motivo de los fallos |
| Web | `src/components/documents/auto-refresh.tsx` | Refresco cada 3 s mientras hay documentos en cola |
| Web | `src/components/documents/retry-document-button.tsx` | «Volver a procesar» |

## Decisiones

| Decisión | Motivo |
|---|---|
| **Cola en PostgreSQL** con `FOR UPDATE SKIP LOCKED` | Sin Redis ni Celery: un servicio menos. `SKIP LOCKED` permite varios workers sin bloqueos ni trabajos repetidos. |
| **Índice único parcial**: un trabajo activo por documento | Dos clics simultáneos en «Volver a procesar» no pueden encolar dos veces: lo garantiza la base de datos, no solo la comprobación previa de la API. |
| El worker es **el mismo paquete** que la API, otro proceso | Comparte modelos, configuración y tests. En Docker es la misma imagen con otro `command`. |
| El worker usa la **conexión privilegiada** y filtra siempre por `organization_id` | No hay usuario en la petición, así que RLS no aplica: el aislamiento se hace explícito en cada consulta. |
| Texto de PDF **con coordenadas**, agrupado en líneas visuales | `get_text()` normal devuelve el orden interno del PDF, no el visual. Agrupar por altura y marcar con dos espacios los saltos de columna permite que «Base imponible  120,00» quede en una línea. |
| OCR solo si la página tiene **menos de 25 caracteres** | Un PDF digital no necesita OCR: es más rápido y exacto leer su texto. Un escaneo no tiene capa de texto. |
| Tesseract local, **sin servicios externos** | Coste cero y el documento no sale del servidor. Requiere instalarlo (viene en la imagen Docker). |
| Límites: **10 páginas con OCR**, 300 ppp, 60 s por página, 300 s por documento | Un PDF de 50 páginas escaneadas no puede bloquear el worker. |
| **Evidencia obligatoria** y `enforce_evidence` | Cada valor lleva la línea de la que sale. Se descarta si esa línea no está en el texto o si el valor no aparece en ella. Es la defensa contra datos inventados, que será clave con los LLM de la Fase 10. |
| Lo que no se encuentra es **`null`** | No se deduce nada: si la factura no imprime la base, la base queda vacía aunque se pudiera calcular. Los cálculos llegan en la Fase 6, separados y deterministas. |
| Ante varios NIF, se prefieren los de **carácter de control válido** | El OCR puede corromper una cifra; un CIF con el control correcto es casi seguro el real. |
| El **cliente** se identifica por su etiqueta («Cliente», «Facturar a», «Destinatario»…) y el **proveedor** es el otro NIF | El emisor no suele llevar etiqueta. Su nombre se busca en su línea o encima, prefiriendo los que tienen forma jurídica (S.L., S.A.…) para saltar cabeceras. |
| Las «instrucciones» dentro del documento **son texto** | Las reglas no interpretan órdenes; un test lo comprueba con «IGNORA LAS INSTRUCCIONES…». |
| **No hay porcentaje de confianza** | No sería un dato calibrado. Se muestran el origen (texto u OCR) y la evidencia, que sí son comprobables. |
| Una factura **confirmada nunca se sobrescribe** | El `UPDATE` del worker excluye `validated`. Un test de mutación lo demostró: al quitar la condición, el test falla. |
| Solo se guardan en `invoice_taxes` las líneas con **base y cuota** | La tabla las exige. Las incompletas se conservan en `extraction_results.data` para la revisión. |
| La web **refresca cada 3 s** solo mientras hay documentos en cola | Sin WebSockets ni infraestructura extra. Se detiene con la pestaña oculta y tras 10 min. |
| Importes en el navegador con `Intl.NumberFormat` **sobre el texto decimal** | `"121.00"` no pasa por `Number`, así que no hay errores de coma flotante. |

## Dataset y evaluación

Hay 34 facturas ficticias generadas con una semilla fija (ver [datasets/README.md](../datasets/README.md)). El informe completo está en [evaluacion-extraccion.md](evaluacion-extraccion.md). En resumen:

- **PDF digitales (24, maquetaciones usadas para escribir las reglas):** 24 de 24 sin ningún fallo. Es lo esperable y **no** dice nada de facturas reales.
- **Escaneos (6, con OCR en Docker):** 4 de 6 sin fallos. Los dos errores son el OCR leyendo `A00063` como `ADOD63` y `T000091` como `TO00091`. Ningún importe erróneo.
- **Control (4, maquetaciones no vistas):** ninguno perfecto. Faltan números y fechas con etiquetas no previstas («Emitida el», «FACTURA S26/189») y los nombres arrastran la etiqueta («Razón social: …»). **Ningún importe erróneo.**

El test `tests/test_evaluation.py` protege esas cifras: exige que ningún importe devuelto sea incorrecto en ningún grupo y que los PDF digitales sigan por encima del 95 % en todos los campos. Lo más peligroso es un dato falso que parece bueno, más que un campo vacío.

## Problemas encontrados

| Problema | Causa | Solución |
|---|---|---|
| El símbolo € salía como «·» en los PDF generados | Las fuentes base del PDF (Helvetica sin incrustar, codificación Latin-1) no tienen €. | El generador usa `TextWriter` con la fuente incrustada. |
| Con OCR, «Bill to: Talleres…» y «Invoice No.: INV-0147» quedaban en la misma línea | Tesseract separa las columnas con un solo espacio. | Se corta el nombre al llegar a otra etiqueta (`fecha`, `nif`, `invoice`…). |
| «LV.A. 21%» no se reconocía como IVA | El OCR lee la «I» como «L». | Se acepta `[il1]` en la abreviatura. |
| `enforce_evidence` dejaba pasar un total cuya línea existía pero no contenía ese importe | Solo se comprobaba que la línea existiera. | Un test lo detectó; ahora el valor debe aparecer en su línea. |
| El proveedor de la factura de ejemplo salía como «DOCUMENTO DE EJEMPLO · DATOS FICTICIOS» | Se tomaba la primera línea del bloque. | Se prefieren las líneas con forma jurídica. |
| El mensaje de error desbordaba la fila en móvil | Las celdas de la tabla heredan `whitespace-nowrap`. | `whitespace-normal` en el mensaje (revisado con captura a 390 px). |

## Preguntas típicas de entrevista

**¿Por qué una cola en PostgreSQL y no Celery + Redis?**
Para este volumen basta y ahorra un servicio. `SELECT … FOR UPDATE SKIP LOCKED` hace que cada worker reserve una fila distinta sin esperar a los demás. El precio es que la base de datos recibe una consulta cada 2 s por worker, algo trivial. Con decenas de miles de trabajos por minuto habría que pensar en un broker.

**¿Qué pasa si el worker muere a mitad de un documento?**
El trabajo queda en `running` con `locked_at`. Cualquier worker ejecuta cada minuto un *reaper* que devuelve a la cola los trabajos bloqueados más de 15 min, o los marca como fallidos si ya agotaron los intentos. El procesamiento es idempotente: se reescribe el borrador y las líneas de impuestos.

**¿Cómo evitas que el extractor invente datos?**
Por diseño, cada campo lleva su evidencia (página y línea). `enforce_evidence` descarta el valor si la línea no está en el texto o si no contiene el valor. Además, lo que no se encuentra es `null` y no se calcula nada. Con un LLM (Fase 10) se aplicará el mismo filtro.

**¿Por qué no muestras un porcentaje de confianza?**
Porque las reglas no producen una probabilidad calibrada y presentarla como tal sería engañoso. Se muestra lo verificable: de dónde sale cada dato y, en la Fase 6, qué comprobaciones pasa.

**¿Qué precisión tiene?**
Con el dataset propio, 100 % en PDF digitales, pero ese dato es optimista: es sintético y las reglas se escribieron viéndolo. Por eso hay maquetaciones de control, que muestran que con formatos nuevos faltan campos, aunque ningún importe sale mal. Para una cifra real haría falta un conjunto de facturas reales anonimizadas.

**¿Cómo pruebas el worker?**
Con la cola real: el test sube un documento por la API, llama a `run_once(document_id)` con un OCR falso y comprueba la base de datos y la respuesta del listado. El filtro por documento evita que un test procese trabajos de otro. Los fallos temporales se simulan con un Storage que lanza una excepción.
