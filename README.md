# Finesba

**Convierte tus facturas en información útil, automáticamente.**

Finesba es una aplicación web SaaS que extrae, valida y analiza facturas mediante OCR e inteligencia artificial. Está pensada para autónomos, pequeñas empresas y departamentos administrativos en España: interfaz en español, importes en euros y validaciones fiscales españolas (NIF/CIF, IVA, IRPF).

> **Estado:** en desarrollo. Fases 1 a 5 de 13 terminadas (entorno, base de datos, autenticación, interfaz principal, subida de documentos y extracción automática). Consulta [Estado del proyecto](#estado-del-proyecto) para ver qué funciona de verdad hoy.

## Problema que resuelve

Introducir facturas a mano es lento y provoca errores: importes mal tecleados, IVA mal calculado, facturas duplicadas o vencimientos olvidados. Finesba lee el documento, propone los datos con el fragmento de texto que los respalda, comprueba las cuentas con código determinista y deja que una persona confirme el resultado.

## Funcionalidades previstas

- Subida múltiple de PDF, JPG y PNG con validación en cliente y servidor.
- Extracción de texto directa (PDF digital) u OCR con Tesseract (escaneos e imágenes).
- Extracción estructurada por reglas (gratis y local) o con IA opcional (Ollama, OpenAI, Gemini).
- Revisión humana en pantalla dividida: documento original junto al formulario editable.
- Detección de incidencias: duplicados, descuadres de IVA, NIF/CIF inválidos, vencimientos, cambios de IBAN.
- Gestión de facturas, proveedores y categorías; dashboard con KPIs y gráficas.
- Exportación a CSV, Excel, JSON y PDF; asistente conversacional sobre tus datos.
- Modo demostración con datos ficticios claramente identificados.

El análisis completo, la arquitectura, el modelo de datos y el plan por fases están en [docs/ANALISIS.md](docs/ANALISIS.md).

## Tecnologías

| Capa | Tecnología |
|---|---|
| Frontend | Next.js 16 (App Router, Cache Components), React 19, TypeScript estricto |
| UI | Tailwind CSS 4, shadcn/ui (Radix), Lucide, next-themes |
| Backend | Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2 asíncrono (asyncpg) |
| Datos | PostgreSQL, Supabase Auth y Storage (local con Supabase CLI) |
| Documentos | PyMuPDF, Tesseract OCR |
| Calidad | Pytest, Ruff, Mypy (strict), ESLint, Prettier, Playwright, GitHub Actions |
| Infraestructura | Docker, Docker Compose |

## Arquitectura

```
Navegador ──► Next.js (servidor) ──► FastAPI ──► PostgreSQL (RLS)
    │                                  │  └────► Supabase Storage (privado)
    └──► Supabase Auth (sesión)        └──► Worker: PDF/OCR → extractor → validación
```

El navegador solo usa Supabase para la sesión; todos los datos pasan por la API, que verifica el JWT, aplica autorización y además ejecuta las consultas bajo Row Level Security. Detalles y diagramas en [docs/ANALISIS.md](docs/ANALISIS.md).

## Requisitos

- Node.js 24 y pnpm 10
- Python 3.12
- Docker Desktop (para Supabase local y las imágenes de la aplicación)
- Tesseract 5 con idioma español (`tesseract-ocr-spa`), solo si ejecutas el worker fuera de Docker y quieres OCR. Sin él, los PDF digitales se procesan igual y los escaneos fallan con un aviso claro

## Instalación y ejecución en local

**Atajo (Windows, una vez instalado):** `.\scripts\dev.ps1` arranca Supabase (si no está), el API en el puerto 8010, el worker y la web en http://localhost:3000; Ctrl+C lo para todo. Opciones: `-ApiPort`, `-WebPort`. Para probar la demo, pulsa «Probar la demo» en la landing. Si PowerShell no deja ejecutar scripts: `powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1`.

```bash
# 1. Supabase local (PostgreSQL, Auth, Storage y Mailpit en Docker)
npx supabase start              # aplica las migraciones y el seed la primera vez
npx supabase status             # muestra las claves locales (PUBLISHABLE_KEY, SECRET_KEY)

# 2. Variables de entorno: copia .env.example y rellena las claves anteriores
#    - sección API -> apps/api/.env  (y .env en la raíz para docker compose)
#    - sección Web -> apps/web/.env.local

# 3. API
cd apps/api
python -m venv .venv
.venv/Scripts/activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# 4. Worker de procesamiento (en otra terminal, mismo entorno)
cd apps/api
python -m app.worker            # lee la cola y extrae los datos de cada documento

# 5. Frontend (en otra terminal)
cd apps/web
pnpm install
pnpm dev                        # http://localhost:3000
```

| Servicio local | URL |
|---|---|
| Aplicación | http://localhost:3000 |
| API (Swagger) | http://localhost:8000/docs |
| Supabase Studio (explorar la BD) | http://127.0.0.1:55323 |
| Mailpit (correos de verificación y recuperación) | http://127.0.0.1:55324 |

Los puertos de Supabase usan la serie 553xx (y no la 543xx por defecto) para convivir con otros proyectos Supabase locales.

Comandos útiles de base de datos:

```bash
npx supabase db reset           # recrea la BD desde las migraciones + seed (borra los datos locales)
npx supabase migration new <nombre>   # nueva migración SQL en supabase/migrations
npx supabase db lint            # linter de funciones y políticas
```

### Con Docker

```bash
docker compose up --build       # API en :8000, worker (con Tesseract) y web en :3000
```

La base de datos la sigue proporcionando `npx supabase start`; los contenedores se conectan a ella mediante `host.docker.internal`. Requiere `SUPABASE_PUBLISHABLE_KEY` y `SUPABASE_SECRET_KEY` en el `.env` de la raíz.

## Variables de entorno

Ver [.env.example](.env.example). Ninguna variable lleva el prefijo `NEXT_PUBLIC_`: el navegador nunca habla con Supabase ni con el API directamente, así que nada de configuración se incrusta en el JavaScript público.

| Variable | Dónde | Descripción |
|---|---|---|
| `ENVIRONMENT` | API | `development`, `test` o `production` (en producción exige `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY` y prohíbe CORS `*`) |
| `LOG_LEVEL` | API | Nivel de log (JSON estructurado) |
| `CORS_ORIGINS` | API | Orígenes permitidos, separados por comas |
| `DATABASE_URL` | API | Conexión a PostgreSQL |
| `SUPABASE_URL` | API y Web | URL de Supabase. La API descarga de ahí las claves públicas para verificar los JWT |
| `SUPABASE_JWT_ISSUER` | API (opcional) | Emisor esperado si la API accede a Supabase por otra URL (Docker) |
| `SUPABASE_PUBLISHABLE_KEY` | Web (y tests) | Clave publicable de Supabase |
| `SUPABASE_SECRET_KEY` | API (y tests) | Solo en el servidor del API: sube, firma y borra documentos en Storage. Sin ella la subida queda desactivada. Los tests la usan para crear usuarios |
| `SUPABASE_PUBLIC_URL` | API (opcional) | URL de Supabase vista por el navegador, para las URLs firmadas, si difiere de `SUPABASE_URL` (Docker) |
| `OCR_LANGUAGE`, `OCR_MAX_PAGES`, `OCR_DPI`, `OCR_TIMEOUT_SECONDS` | Worker (opcional) | Idioma de Tesseract (`spa`), páginas escaneadas máximas por documento (10), resolución (300 ppp) y tiempo máximo por página (60 s) |
| `WORKER_POLL_SECONDS`, `WORKER_JOB_TIMEOUT_SECONDS`, `WORKER_STALE_AFTER_SECONDS` | Worker (opcional) | Espera entre consultas a la cola (2 s), tiempo máximo por documento (300 s) y antigüedad a partir de la cual un trabajo «en curso» se considera abandonado (900 s) |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Worker y API (opcional) | Ollama local. Con los dos, se ofrece en «Mi cuenta» |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_EUR_PER_MTOK_INPUT`, `OPENAI_EUR_PER_MTOK_OUTPUT` (y `OPENAI_BASE_URL`) | Worker y API (opcional) | OpenAI. Solo se ofrece con clave, modelo **y precios** (euros por millón de tokens), para poder calcular el coste y respetar el límite |
| `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_EUR_PER_MTOK_INPUT`, `GEMINI_EUR_PER_MTOK_OUTPUT` (y `GEMINI_BASE_URL`) | Worker y API (opcional) | Google Gemini, con las mismas condiciones |
| `ASSISTANT_DAILY_QUESTIONS` | API (opcional) | Preguntas al asistente interpretadas con IA al día por espacio de trabajo (200). Las que entienden las reglas no cuentan |
| `RATE_LIMIT_ENABLED`, `RATE_LIMIT_PER_MINUTE`, `RATE_LIMIT_UPLOADS_PER_MINUTE`, `RATE_LIMIT_EXPORTS_PER_MINUTE`, `RATE_LIMIT_ASSISTANT_PER_MINUTE` | API (opcional) | Peticiones por usuario y minuto: en general (600), subidas y reprocesados (60), exportaciones (20) y preguntas al asistente (30). Al superarlas, 429 `rate_limited` con `Retry-After` |
| `MAX_JSON_BODY_BYTES` | API (opcional) | Tamaño máximo de un cuerpo JSON (1 MiB); más, 413 `payload_too_large`. La subida de archivos usa su propio límite |
| `AI_MONTHLY_BUDGET_EUR`, `AI_DAILY_DOCUMENTS` | Worker y API (opcional) | Límites por espacio de trabajo: gasto mensual (5 €) y facturas al día con IA (100). Al superarlos, se lee con reglas |
| `AI_TIMEOUT_SECONDS`, `AI_MAX_RETRIES`, `AI_MAX_INPUT_CHARS`, `AI_MAX_OUTPUT_TOKENS` | Worker (opcional) | Tiempo por llamada (60 s), reintentos ante fallos temporales (2), texto máximo enviado (24.000 caracteres) y tokens máximos de respuesta (2.000) |
| `API_INTERNAL_URL` | Web | URL del API vista por el servidor de Next.js |
| `SITE_URL` | Web | URL pública del frontend (enlaces de los correos y redirecciones). Si empieza por `https://` al compilar, la web envía HSTS |

## API

Con la API en marcha y `ENVIRONMENT` distinto de `production`:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

Todas las peticiones autenticadas tienen un límite por usuario (429 `rate_limited` con la cabecera `Retry-After`), y los cuerpos JSON, un tamaño máximo (413 `payload_too_large`). Ver [docs/fase-12-seguridad.md](docs/fase-12-seguridad.md).

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| GET | `/health/live` | No | El proceso está vivo |
| POST | `/v1/demo/sessions` | No | Crea una cuenta demo temporal con datos ficticios y devuelve sus credenciales (solo la llama el servidor de la web, que inicia la sesión). `X-Client-IP` para el límite por visitante. 429 `demo_rate_limited`, 503 `demo_busy` / `demo_unavailable` |
| GET | `/health/ready` | No | Estado de dependencias (PostgreSQL y almacenamiento). 503 si alguna falla |
| GET | `/v1/me` | Sí | Perfil, preferencias y organizaciones del usuario |
| PATCH | `/v1/me/profile` | Sí | Actualiza el nombre |
| PATCH | `/v1/me/settings` | Sí | Actualiza preferencias (tema, notificaciones) |
| GET | `/v1/me/ai` | Sí | Proveedores de IA del servidor (configurados o no, con precios), el elegido, la fecha del consentimiento y el consumo del mes del espacio de trabajo |
| PUT | `/v1/me/ai` | Sí | Elige proveedor (`rules`, `ollama`, `openai`, `gemini`). Los externos exigen `consent: true` (422 `consent_required`); uno no configurado da 422 `ai_provider_unavailable`. Volver a uno local retira el consentimiento |
| POST | `/v1/assistant/ask` | Sí | Pregunta al asistente (`{"question": "…"}`, hasta 300 caracteres). Responde con una de 7 funciones fijas (gasto, pendientes de pago, vencimientos, proveedores con más gasto, IVA soportado, categorías que suben, por revisar): texto, cifras, periodo y las facturas de las que sale. Cualquier miembro, también lectores. No guarda la pregunta |
| DELETE | `/v1/me` | Sí | Elimina la cuenta, sus datos y sus archivos. Cuerpo: `{"confirmation": "ELIMINAR"}` |
| POST | `/v1/documents` | Sí | Sube un documento. Cuerpo: el archivo en binario; nombre en `X-Filename` (codificado como URL). 201 con `duplicate_of` si ya existía uno idéntico |
| GET | `/v1/documents?limit&offset` | Sí | Historial de documentos de la organización activa, con su estado, el resumen de los datos leídos (`summary`) y el motivo de un fallo (`error_message`) |
| POST | `/v1/documents/{id}/reprocess` | Sí | Vuelve a encolar el documento. 409 si ya está en cola o su factura está confirmada |
| GET | `/v1/documents/{id}/url?download` | Sí | URL firmada temporal (120 s) para ver o descargar el archivo |
| DELETE | `/v1/documents/{id}` | Sí | Elimina el documento, su factura pendiente y el archivo. 409 si la factura ya está confirmada |
| GET | `/v1/documents/{id}/pages/{n}?zoom=1\|2&rotate=0\|90\|180\|270` | Sí | Imagen JPEG de la página `n` para el visor de la revisión, opcionalmente girada en sentido horario (caché privada de 10 min) |
| GET | `/v1/invoices/counts` | Sí | Facturas por estado y la siguiente pendiente de revisión (`next_review_id`) |
| GET | `/v1/invoices/{id}` | Sí | Datos de la factura, extracción con evidencias, alertas recalculadas y permisos (`can_edit`, `can_write`) |
| POST | `/v1/invoices/{id}/check` | Sí | Calcula las alertas de un borrador **sin guardarlo** (comprobación en vivo) |
| PUT | `/v1/invoices/{id}` | Sí | Guarda el borrador. Importes como texto español (`"1.234,56"`); `expected_updated_at` evita sobrescribir cambios ajenos (409 `invoice_modified`) |
| POST | `/v1/invoices/{id}/validate` | Sí | Confirma la factura: 422 `invoice_has_errors` si hay errores; 409 `warnings_not_acknowledged` si hay avisos y no se envía `acknowledge_warnings: true`. Vincula o crea el proveedor |
| POST | `/v1/invoices/{id}/reopen` | Sí | Devuelve una factura confirmada a «Pendiente de revisión» |
| GET | `/v1/invoices?q&status&payment&category&supplier_id&tag&date_from&date_to&min_total&max_total&sort&order&limit&offset` | Sí | Listado con búsqueda (proveedor, número o NIF), filtros, orden y paginación. `payment`: `pending`, `overdue` o `paid` (vencida = no pagada y con vencimiento anterior a hoy en España); `category=none` = sin categoría |
| GET | `/v1/invoices/tags` | Sí | Etiquetas en uso y cuántas facturas tiene cada una |
| POST | `/v1/invoices/bulk` | Sí | Acción sobre hasta 100 facturas: `set_category`, `add_tag`, `remove_tag`, `mark_paid` (con `paid_at`), `mark_pending`. Devuelve `updated` y `skipped` (el pago solo se registra en facturas confirmadas) |
| PATCH | `/v1/invoices/{id}/details` | Sí | Etiquetas, notas, pago y (si está confirmada) categoría, sin tocar los datos fiscales. Solo cambian los campos enviados; `expected_updated_at` obligatorio |
| GET | `/v1/invoices/{id}/history` | Sí | Últimos 50 cambios de la factura y su documento (del registro de auditoría; nunca el contenido de las notas) |
| GET | `/v1/exports/invoices?format=csv\|xlsx\|json\|pdf&date_from&date_to&supplier_id&category&status&payment&id` | Sí | Descarga de facturas: CSV (`;`, coma decimal, BOM, para Excel en español), Excel (hojas de facturas, impuestos e información), JSON (fechas ISO, importes como texto) o informe PDF. `supplier_id`, `category` (UUID o `none`), `status` e `id` admiten varios valores. CSV y Excel protegidos contra la inyección de fórmulas; se registra en la auditoría. Máximo 5.000 facturas (422 `export_too_large`) |
| GET | `/v1/dashboard?date_from&date_to&supplier_id&category&status` | Sí | Indicadores y series calculados en PostgreSQL: gasto del periodo y del mes, pagos (pendientes, vencidas, pagadas), IVA/IGIC soportado, proveedores, facturas por estado, evolución mensual, gasto por categoría y proveedor, mes frente al anterior, próximos vencimientos y ahorro de tiempo estimado. Importes: solo confirmadas en euros. Periodo por defecto: últimos 12 meses (máx. 5 años; 422 `invalid_period`) |
| GET, POST | `/v1/suppliers` | Sí | Listado con búsqueda, orden (`name`, `invoices`, `spend`, `last_invoice`) y estadísticas de facturas confirmadas / alta manual (409 `supplier_exists` si el NIF ya existe) |
| GET, PATCH, DELETE | `/v1/suppliers/{id}` | Sí | Ficha con estadísticas / edición con control de concurrencia / baja (sus facturas se conservan con el nombre impreso) |
| GET, POST | `/v1/categories` | Sí | Categorías comunes y propias, con cuántas facturas y proveedores las usan / alta (409 `category_exists` si el nombre ya existe, sin distinguir mayúsculas) |
| PATCH, DELETE | `/v1/categories/{id}` | Sí | Renombrar o cambiar el color / borrar una categoría propia (las comunes devuelven 409 `category_is_system`) |

Autenticación: cabecera `Authorization: Bearer <access_token de Supabase>`. Todos los errores siguen el formato `{"error": {"code", "message", "request_id", "details?"}}` y toda respuesta incluye `X-Request-ID` y cabeceras de seguridad.

## Base de datos

El esquema completo (15 entidades, con el diagrama entidad-relación) está en [docs/ANALISIS.md](docs/ANALISIS.md#3-modelo-de-base-de-datos) y las migraciones en [supabase/migrations](supabase/migrations). Puntos clave:

- Importes en `NUMERIC(14,2)`, porcentajes en `NUMERIC(5,2)`; nunca `float`.
- Toda tabla de negocio lleva `organization_id`, protegido con claves foráneas compuestas para que un registro hijo no pueda pertenecer a otra organización que su padre.
- Row Level Security en todas las tablas; la API ejecuta las consultas con la identidad del usuario, así que RLS también se aplica a sus peticiones.
- Al registrarse se crean automáticamente perfil, preferencias y una organización personal (trigger en `auth.users`).

## Pruebas

```bash
# API (Supabase local en marcha; las claves se leen de apps/api/.env)
cd apps/api
pytest -q                       # unitarios + integración (los de integración se omiten si no hay Supabase)
                                # ¡sin el worker en marcha! Los tests procesan la cola ellos mismos y el worker se la «robaría»
pytest -q -m "not integration"  # solo unitarios
ruff check . && ruff format --check . && mypy app tests

# Evaluación de la extracción sobre el dataset ficticio (informe en docs/)
python -m app.extraction.evaluation --report ../../docs/evaluacion-extraccion.md
python ../../datasets/generate.py   # regenera el dataset (determinista)

# Web
cd apps/web
pnpm lint && pnpm format:check && pnpm typecheck && pnpm build
pnpm exec playwright install chromium   # solo la primera vez
pnpm test:e2e                   # requiere la API en :8000, el worker y Supabase local (lee los correos en Mailpit)
E2E_PORT=3123 pnpm test:e2e     # en otro puerto (si ya tienes `pnpm dev` en el 3000: Playwright lo reutilizaría)
API_INTERNAL_URL=http://localhost:8010 E2E_PORT=3123 pnpm test:e2e   # si el puerto 8000 está ocupado: arranca el API con --port 8010
# La prueba de IA (e2e/ai.spec.ts) necesita el API y el worker con un OpenAI FALSO que no
# envía nada fuera: OPENAI_API_KEY=clave-falsa-e2e OPENAI_MODEL=modelo-e2e
# OPENAI_BASE_URL=http://127.0.0.1:9/v1 OPENAI_EUR_PER_MTOK_INPUT=1 OPENAI_EUR_PER_MTOK_OUTPUT=4 AI_MAX_RETRIES=0
# La de la demo (e2e/demo.spec.ts) crea cuentas desde la misma IP: sube el límite con
# DEMO_SIGNUPS_PER_CLIENT_PER_HOUR=50 al arrancar el API.
```

| Suite | Tests | Qué cubre |
|---|---|---|
| API unitarios | 261 | **Demo**: 50 facturas y 15 proveedores en 12 meses para distintas fechas, NIF/CIF e IBAN válidos salvo los errores intencionados, nombres claramente ficticios, datos deterministas, y las reglas leen los PDF generados (y un nombre que empieza por «Tel…» ya no se descarta como línea de teléfono); **Endurecimiento**: límite de peticiones por usuario y categoría (429 con `Retry-After`, reposición, cubos independientes), cuerpos JSON demasiado grandes (413, también sin `Content-Length`); **Asistente**: periodos en español («la semana que viene», «en octubre», «el mes pasado» como base de comparación), preguntas que las reglas entienden y las que no («borra todo»), el modelo solo ve la pregunta y solo puede elegir función y periodo de listas cerradas; **IA**: adaptadores de Ollama, OpenAI y Gemini con un transporte simulado (formato de petición, clave en cabecera y nunca en la URL, tokens, reintentos limitados solo en fallos temporales, respuestas rechazadas o cortadas), esquema válido para el modo estricto, catálogo que exige precios, costes con Decimal, valores inventados o con la línea equivocada descartados, instrucciones dentro del documento tratadas como datos, delimitadores que el documento no puede cerrar, fusión con las reglas; **Exportación**: CSV para Excel en español, celdas de Excel tipadas y sin fórmulas, JSON, informe PDF que muestra literalmente las etiquetas de un texto hostil, totales que no mezclan monedas, neutralización de `= + - @`; **Comprobaciones fiscales** (campos obligatorios, cuadre base + impuestos − retención = total, cuota de cada línea, tipos de IVA/IGIC/recargo habituales, NIF/CIF e IBAN, fechas, duplicados, cambio de IBAN), importes escritos a mano (`1.234,56`, ambigüedades rechazadas), imágenes de página y su caché, Extracción por reglas (facturas clásicas, IRPF, tablas multi-tipo, datos ausentes = `null`, instrucciones dentro del documento), verificación de evidencias, texto de PDF y OCR, NIF/NIE/CIF, IBAN, importes y fechas, **evaluación sobre 34 facturas ficticias**, esquemas de gestión (etiquetas normalizadas y sin duplicados, notas multilínea, IBAN y correo de proveedor, acciones en lote coherentes) (los 6 escaneos solo se evalúan si hay Tesseract: en Docker y CI), Configuración, errores, cabeceras, CORS, verificación de JWT (firma, caducidad, emisor, audiencia, rol, confusión de algoritmos, `alg: none`), validación de archivos (firma real, extensión, PDF dañado o cifrado, páginas, imágenes truncadas o gigantes, nombres), cliente de Storage |
| API integración | 83 | **Demo**: alta con datos ficticios, archivos en Storage, panel con datos, las 8 por revisar procesadas por el worker real con sus alertas (descuadre, CIF no válido, cambio de IBAN, duplicado, IVA poco habitual), IA externa bloqueada, aislamiento de otra cuenta, límite por visitante (429), tope de documentos, demo desactivada (503), caducidad que borra usuario, datos y archivos; Asistente con la base de datos real: cada función con sus cifras y referencias, otra cuenta nunca aparece, lectores pueden preguntar, la pregunta no se guarda, el modelo simulado solo interpreta lo que las reglas no entienden (sin ver datos), coste y respaldos; IA con un modelo simulado: elección y consentimiento (y la restricción de la base de datos), lectura con coste registrado, respaldo con reglas y su motivo (servicio caído, presupuesto, límite diario, proveedor retirado), usuarios de reglas que nunca llegan al proveedor; Exportación: filtros (fechas, varios proveedores y categorías, sin categoría, estado, pago, selección), aislamiento entre cuentas, cabeceras de descarga, protección de fórmulas en CSV y Excel, auditoría, lectores, límite de filas y parámetros inválidos; Dashboard: periodo por defecto sin huecos, indicadores y series con facturas de varios meses, otras monedas excluidas de los importes, sin revisar sin gasto, aislamiento entre cuentas, filtros (proveedor, categoría, estado, fechas), periodos inválidos, ahorro de tiempo con la extracción y la confirmación reales; Gestión: listado con búsqueda, filtros, orden y paginación, parámetros inválidos, detalles y pago (solo en confirmadas, sin fechas futuras), historial sin el contenido de las notas, acciones en lote con facturas ajenas ignoradas, rol viewer, proveedores (alta, NIF duplicado, estadísticas, edición con conflicto, baja que conserva las facturas, aislamiento entre cuentas), categorías (comunes de solo lectura, duplicados sin distinguir mayúsculas); Revisión: detalle con evidencias y alertas, imágenes de página (y 404 para otra cuenta), borrador con importes en español y conflicto de edición, comprobación sin guardar, confirmación (errores bloquean, avisos requieren reconocimiento, proveedor vinculado, auditoría, alertas resueltas), duplicados y cambio de IBAN, reabrir, rol viewer, categorías, documento fallido completado a mano, recuentos; Worker con la cola real: subida → borrador pendiente de revisión, resultados y evidencias guardados, documento ilegible sin reintento, error temporal con reintento diferido, reprocesado, factura confirmada nunca sobrescrita, trabajos abandonados, tabla de impuestos multi-tipo; Alta automática de cuenta, endpoints de cuenta, aislamiento RLS entre usuarios, escalada de privilegios, rol viewer, auditoría inmutable, rol anónimo, borrado de cuenta (incluidos sus archivos), coherencia ORM-esquema, subida, duplicados, límites, URLs firmadas, acceso entre organizaciones (API y Storage directo), borrado de documentos |
| E2E (Playwright) | 50 | **Demo**: «Probar la demo» desde la landing → panel con el aviso de datos ficticios, las 8 por revisar procesadas por el worker, proveedores ficticios y la IA bloqueada en «Mi cuenta»; **Seguridad**: cabeceras y CSP presentes, un recurso de otro origen se bloquea, y la landing, el acceso, la revisión, el panel, el asistente y la exportación funcionan sin ninguna infracción de la CSP; Asistente: una sugerencia responde con la factura confirmada y la enlaza; una pregunta que no entiende propone otras; Elegir OpenAI exige consentimiento; con un «OpenAI» falso que no responde, la factura se lee con reglas y la revisión lo explica; volver a reglas, Exportar desde /exportar (CSV, Excel y PDF descargados y comprobados, filtro de categoría, periodo inválido que vuelve al formulario con lo elegido) y desde la selección de la tabla (JSON), Visor que gira la página (imagen generada girada en el API) y «Volver a leer» desde la revisión, Dashboard con el worker real (estado vacío, indicadores, rankings, tabla de la evolución mensual, filtro de estado en la URL, periodo inválido, pago reflejado en los indicadores), Gestión con el worker real (búsqueda y filtros en la URL, valores inválidos ignorados, etiqueta y pago en lote, menú de cada fila con el original y borrado de una factura sin confirmar, detalles e historial de una factura, ficha y edición de proveedor, NIF duplicado con enlace al existente, alta y baja de proveedor, categorías: crear, duplicado, renombrar y borrar), Revisión con el worker real (visor, origen de cada dato, comprobación en vivo, sugerencias «Usar», confirmación, panel con recuentos, reabrir; errores que bloquean y formato validado en el servidor; documento ilegible completado a mano; acceso desde otra cuenta), Extracción con el worker real (resumen en el historial), error con reintento, Subida múltiple con progreso, rechazo en navegador y servidor, aviso de duplicados, apertura y descarga con URL firmada, borrado con confirmación, acceso desde otra cuenta, CSRF, Registro con verificación real de correo, login/logout, correo sin confirmar, validaciones, redirección abierta, recuperación de contraseña, enlace manipulado, cookies httpOnly, perfil, cambio de contraseña, eliminación de cuenta, landing (anclas, FAQ, menú móvil), enlace de salto, 404, menú lateral (Ctrl+B, persistencia, móvil, secciones deshabilitadas) |

## Estado del proyecto

| Fase | Estado |
|---|---|
| 1 · Arquitectura, repositorio y entorno | Terminada |
| 2 · Base de datos y autenticación | Terminada |
| 3 · Interfaz principal y navegación | Terminada |
| 4 · Subida y almacenamiento de documentos | Terminada |
| 5 · Texto, OCR y extracción por reglas | Terminada |
| 6 · Revisión, validaciones y confirmación | Terminada |
| 7 · Tabla de facturas, proveedores y categorías | Terminada |
| 8 · Dashboard y estadísticas | Terminada (**MVP completo**) |
| 9 · Exportación de datos | Terminada |
| 10 · IA opcional (Ollama, OpenAI, Gemini) | Terminada |
| 11 · Asistente con funciones controladas | Terminada |
| 12 · Endurecimiento y seguridad | Terminada |
| 13 · Modo demostración y despliegue | Terminada |

**Funciona hoy:** modo demostración sin datos personales («Probar la demo» en la landing y en el acceso): una cuenta temporal y aislada con 15 proveedores y 50 facturas ficticias en 12 meses (pagadas, pendientes y vencidas, 8 por revisar con errores intencionados y duplicados que pasan por el procesamiento real), PDF generados con un aviso de documento ficticio, aviso permanente en la aplicación, solo reglas (sin IA externa), límites de altas y de documentos, y borrado automático a las 24 horas; guía de despliegue con Supabase en la nube, Docker y HTTPS ([docs/despliegue.md](docs/despliegue.md)); límite de peticiones por usuario, tope de tamaño de las peticiones, CSP estricta en la web, auditoría de dependencias en la CI y exportaciones generadas sin bloquear el API; asistente de preguntas sobre tus facturas («¿Cuánto he gastado este mes?», «¿Qué vence esta semana?») que responde con funciones fijas del backend y enseña las facturas de las que sale cada cifra; lectura opcional con IA (Ollama local, OpenAI o Gemini) elegida por cada persona en «Mi cuenta», con consentimiento explícito para los externos, límites de gasto y de uso por espacio de trabajo, coste registrado por factura y respaldo automático con reglas; exportación a CSV, Excel, JSON e informe PDF eligiendo periodo, categorías, proveedores y estado, o de una selección de la tabla de facturas, protegida contra la inyección de fórmulas; dashboard con indicadores y gráficas calculados en la base de datos (gasto del mes y del periodo, pagos pendientes, vencidos y pagados, IVA soportado, proveedores, facturas por estado, evolución mensual, gasto por categoría y proveedor, comparación con el mes anterior, próximos vencimientos y un ahorro de tiempo estimado que explica su cálculo), con filtros de periodo, proveedor, categoría y estado en la URL; tabla de facturas con búsqueda, filtros (estado, pago, categoría, proveedor, etiqueta, fechas e importes) guardados en la URL, orden, paginación acciones en lote (categoría, etiquetas, pago) y, en cada fila, abrir o descargar el original y eliminar con confirmación; etiquetas, notas internas, registro de pago e historial de cambios de cada factura; proveedores con estadísticas de lo confirmado, alta, edición y baja; categorías propias con color, además de las comunes; pantalla de revisión con el documento original junto al formulario (en móvil, en pestañas), el fragmento del documento del que sale cada dato, comprobaciones fiscales deterministas en vivo con sugerencias que se aplican solo si la persona las pulsa, guardado de borrador, confirmación (los errores la impiden y los avisos hay que reconocerlos), reapertura, proveedor vinculado automáticamente y panel con el estado real de las facturas; lectura automática de cada factura subida (texto de PDF digitales u OCR local de escaneos y fotos) y extracción por reglas de proveedor, NIF, número, fechas, bases, impuestos, retenciones y total, con la línea de origen de cada dato; cola de procesamiento con reintentos; resumen y errores en el historial; subida múltiple de facturas (PDF, JPG, PNG) con progreso, validación del contenido real en el servidor, almacenamiento privado, apertura y descarga con URLs firmadas, historial y borrado; landing pública, página de estado del servicio, shell de la aplicación con menú lateral plegable, registro con verificación de correo, inicio y cierre de sesión, recuperación y cambio de contraseña, perfil, preferencia de tema, eliminación de cuenta, rutas protegidas, base de datos completa con RLS y aislamiento entre usuarios probado. Explicación del código en [docs/fase-02-autenticacion.md](docs/fase-02-autenticacion.md) [docs/fase-03-interfaz.md](docs/fase-03-interfaz.md) [docs/fase-04-documentos.md](docs/fase-04-documentos.md) y [docs/fase-05-extraccion.md](docs/fase-05-extraccion.md) y [docs/fase-06-revision.md](docs/fase-06-revision.md) [docs/fase-07-gestion.md](docs/fase-07-gestion.md), [docs/fase-08-dashboard.md](docs/fase-08-dashboard.md), [docs/fase-09-exportacion.md](docs/fase-09-exportacion.md) y [docs/fase-10-ia.md](docs/fase-10-ia.md) y [docs/fase-11-asistente.md](docs/fase-11-asistente.md) y [docs/fase-12-seguridad.md](docs/fase-12-seguridad.md) y [docs/fase-13-demo-despliegue.md](docs/fase-13-demo-despliegue.md). Resultados de la extracción: [docs/evaluacion-extraccion.md](docs/evaluacion-extraccion.md).

## Limitaciones actuales

- Demo: el límite por visitante usa la IP (detrás de una misma red, varios visitantes cuentan como uno y una IP cambiante lo esquiva; el límite global de altas por hora y de demos activas lo acota). Las 8 facturas por revisar las lee el worker al crear la demo: si el worker está parado, aparecen como «en proceso». Las fechas son relativas al día de creación. Las 42 confirmadas se cargan ya confirmadas (no pasan por la lectura) para que el panel tenga datos al instante. Entrar en la demo cierra la sesión que hubiera abierta en ese navegador.
- Seguridad: el límite de peticiones vive en la memoria de cada proceso del API (con varias réplicas, cada una cuenta por su lado; haría falta Redis). La CSP permite scripts en línea (`'unsafe-inline'`) porque los nonces obligarían a renderizar cada página en cada petición. Una exportación grande (5.000 facturas en Excel, unos 2,4 s) se genera en un hilo, pero mientras tanto las demás peticiones pueden tardar hasta 1 s. No se ha hecho una auditoría de seguridad externa.
- Asistente: entiende 7 tipos de pregunta (ver API) y periodos sencillos; preguntas compuestas («gasto en papelería de Movistar en marzo») no se filtran por proveedor ni categoría todavía. No recuerda la conversación: cada pregunta se responde sola. Los importes son solo de facturas confirmadas y en euros. Con un modelo de IA, solo se interpretan con él las preguntas que las reglas no entienden.
- IA: la evidencia garantiza que cada dato está **escrito** en la factura, no que sea el campo correcto; un texto malicioso con un importe podría colarse en otro campo, y por eso siempre hay revisión y comprobaciones de cuadre. Solo se ha probado con respuestas simuladas: la calidad real depende del modelo que configures. El proveedor lo elige cada persona y se aplica a lo que ella sube. El límite mensual se comprueba antes de cada factura, así que dos lecturas simultáneas pueden superarlo por el coste de una. El coste es una estimación con los precios configurados; la referencia es la factura del proveedor.
- Los importes del dashboard solo cuentan facturas confirmadas en euros, por fecha de emisión; las de otras monedas se cuentan aparte, sin convertir. Los indicadores de pago son de las facturas emitidas en el periodo (los «Próximos vencimientos» no dependen del periodo).
- El «ahorro de tiempo estimado» es una estimación con un supuesto fijo (8 s por dato leído y confirmado sin cambios), no una medición, y no descuenta el tiempo de revisión.
- Exportación: máximo 5.000 facturas por archivo (el archivo se genera en la petición, sin cola); el informe PDF usa Helvetica, que no muestra caracteres fuera del alfabeto latino; el formulario lista los 100 primeros proveedores (para otros, se exporta una selección de la tabla).
- El filtro de proveedor del dashboard ofrece los 100 primeros por orden alfabético (desde la ficha de un proveedor se llega a sus facturas).
- La búsqueda distingue tildes: «papeleria» no encuentra «Papelería» (sí «papeler»). Los filtros de importe comparan el total tal cual, sin convertir monedas.
- Los totales por proveedor solo suman facturas confirmadas en euros; si tiene facturas en otras monedas se indica, pero no se convierten.
- La selección para acciones en lote se limita a la página visible (25 facturas; el API admite hasta 100 por petición).
- El pago es «pendiente» o «pagada» con una fecha: no hay pagos parciales ni conciliación bancaria. «Vencida» se calcula con la fecha de hoy en España.
- El historial muestra «Tú», «Otro miembro» o «Finesba», no el nombre de cada persona (los perfiles son privados entre cuentas).
- Las comprobaciones avisan, no deciden: un tipo de IVA poco habitual o un posible duplicado pueden ser correctos. Las sugerencias («Usar 145,20») son el resultado de la suma, no un dato leído: compruébalas con el documento.
- La detección de duplicados compara NIF (o nombre) del proveedor y número de factura; no detecta duplicados con el número mal leído.
- Las imágenes de página se generan en el servidor y se guardan en una caché en memoria por proceso (64 páginas); con varios procesos del API cada uno tiene la suya.
- La extracción por reglas funciona bien con maquetaciones parecidas a las del dataset, pero con formatos nuevos deja campos vacíos o, en nombres, arrastra la etiqueta («Razón social: …»). Ver la [evaluación](docs/evaluacion-extraccion.md): el dataset es ficticio y creado por el propio proyecto, así que sus cifras **no** miden la precisión con facturas reales.
- No se extraen ni se pueden editar las líneas de concepto (cantidad, precio): solo los totales y el desglose de impuestos.
- El OCR (Tesseract) confunde a veces letras y cifras parecidas (O/0, D/0) en números de factura. Funciona peor con fotos torcidas, oscuras o de baja resolución.
- Sin Tesseract instalado (p. ej. el worker en Windows sin instalarlo), los escaneos fallan con el aviso «OCR no disponible»; los PDF digitales funcionan.
- Si Storage falla justo después de borrar una cuenta o un documento, el archivo queda sin referencia (inaccesible, porque ya nadie puede firmar una URL para él) y se registra en el log para borrarlo a mano. No hay todavía una tarea automática de limpieza.
- Las URLs firmadas son válidas durante 120 s para cualquiera que tenga el enlace; la web las genera en el momento del clic y no las muestra en la página.
- Los clientes de correo que «previsualizan» enlaces podrían consumir el enlace de un solo uso antes que el usuario; en ese caso hay que solicitar uno nuevo.
- PyMuPDF tiene licencia AGPL-3.0: ver [riesgos](docs/ANALISIS.md#8-riesgos-y-limitaciones) antes de comercializar.

## Despliegue

Guía completa en [docs/despliegue.md](docs/despliegue.md): Supabase en la nube (plan Free) y web, API y worker en un VPS con Docker y HTTPS automático con Caddy ([`deploy/`](deploy)).

```bash
npx supabase link --project-ref TU-PROYECTO && npx supabase db push
psql "$DATABASE_URL" -f supabase/seed.sql
cp deploy/.env.production.example deploy/.env.production   # rellénalo
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.production up -d --build
```

Coste orientativo (diciembre de 2026): 0 € en local; unos 6 €/mes con Supabase Free y un VPS pequeño. Fuentes y detalles en la guía.

## Privacidad

Finesba se diseña siguiendo principios del RGPD (minimización, almacenamiento privado, borrado de cuenta, sin envío a terceros sin consentimiento). Esto **no** equivale a una certificación de cumplimiento: requiere una evaluación específica.
