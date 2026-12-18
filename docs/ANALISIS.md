# Finesba · Análisis de requisitos y arquitectura

> Documento vivo. Recoge las decisiones técnicas y el plan de desarrollo.
> Última revisión: Fase 13 (diciembre de 2026).

## 1. Arquitectura propuesta

```mermaid
flowchart LR
    subgraph Navegador
        UI[Next.js · React<br/>shadcn/ui · Recharts]
    end
    subgraph Servidor Next.js
        RSC[Server Components<br/>Server Actions]
    end
    subgraph API[FastAPI]
        R[Rutas REST /v1] --> S[Servicios de dominio]
        S --> REPO[Repositorios SQLAlchemy]
        S --> PIPE[Pipeline de extracción]
        PIPE --> AI[Adaptadores IA<br/>reglas · Ollama · OpenAI · Gemini]
    end
    W[Worker de procesamiento<br/>mismo código que la API]
    subgraph Supabase[Supabase · local con Docker o plan gratuito]
        AUTH[Auth]
        PG[(PostgreSQL + RLS)]
        ST[(Storage privado)]
    end

    UI -- sesión --> AUTH
    UI --> RSC
    RSC -- JWT del usuario --> R
    R -- verifica JWT --> AUTH
    REPO --> PG
    S -- URLs firmadas temporales --> ST
    W -- cola en PostgreSQL --> PG
    W --> PIPE
```

### Principios

| Decisión | Motivo |
|---|---|
| **El navegador solo habla con Supabase para la autenticación.** Todos los datos pasan por FastAPI. | Un único punto donde aplicar autorización, validación, límites y auditoría. |
| **Autorización en el backend + RLS en PostgreSQL** (defensa en profundidad). La API ejecuta cada transacción con el rol `authenticated` y los *claims* del JWT del usuario (`SET LOCAL ROLE` + `request.jwt.claims`). | Si un endpoint olvidara filtrar por organización, RLS seguiría impidiendo ver datos ajenos. Usar el superusuario anularía RLS. |
| **Multiempresa desde el primer día.** Toda tabla de negocio lleva `organization_id`. Al registrarse se crea una organización personal con rol `owner`. | Añadir *tenancy* más tarde obliga a migrar todos los datos. Coste ahora: una columna y una política por tabla. |
| **Cola de trabajos en PostgreSQL** (`processing_jobs` + `SELECT … FOR UPDATE SKIP LOCKED`) en lugar de Redis/Celery. | Un servicio menos que operar y pagar; suficiente para miles de facturas/día. El worker es el mismo paquete Python. |
| **Esquema como SQL versionado** en `supabase/migrations` (no Alembic). | Las políticas RLS, *triggers* y funciones son SQL nativo; mantener dos fuentes de verdad causa desincronización. SQLAlchemy solo *lee* el esquema. |
| **Importes en `NUMERIC(14,2)` y `Decimal` en Python.** La IA nunca calcula. | `float` produce errores de redondeo (0,1 + 0,2 ≠ 0,3). Los cálculos fiscales deben ser deterministas y auditables. |
| **Proveedor de IA intercambiable** detrás de una interfaz (`InvoiceExtractor`). Por defecto: reglas + expresiones regulares (gratis, local). | Requisito de funcionar sin pagar. Cambiar de proveedor = una variable de entorno. |
| **Estado de procesamiento y estado de pago separados.** "Vencida" no se almacena: se deriva de `due_date` en la vista `invoice_payment_view`. | Son ciclos de vida independientes. Un estado "vencida" guardado quedaría desactualizado sin un proceso diario. |
| **La verificación de JWT usa las claves públicas (JWKS, ES256)**, no un secreto compartido. | La API no necesita ningún secreto para autenticar; con la clave pública solo se puede verificar, no firmar. |
| **Cookies de sesión `httpOnly`** y ningún cliente de Supabase en el navegador. | Un XSS no podría leer los tokens. Todo pasa por Server Actions y el servidor de Next.js. |

### Sustituciones respecto a la propuesta original

Ninguna tecnología se ha sustituido. Dos precisiones:

- **Tesseract no está instalado en Windows** en este equipo. La imagen Docker de la API lo incluye (con el idioma español). Para ejecutar el OCR fuera de Docker hay que instalarlo aparte (ver README).
- **Migraciones con Supabase CLI en lugar de Alembic**, por el motivo indicado arriba.

## 2. Estructura de carpetas

```
Finesba/
├── apps/
│   ├── api/                      # Backend Python (FastAPI)
│   │   ├── app/
│   │   │   ├── main.py           # Application factory
│   │   │   ├── core/             # Configuración, errores, logging, middleware, seguridad
│   │   │   ├── api/routes/       # Endpoints HTTP (capa fina: valida y delega)
│   │   │   ├── db/               # Sesión SQLAlchemy y modelos de lectura
│   │   │   ├── domain/           # Reglas puras: importes, fechas, NIF/NIE/CIF, IBAN, archivos  [Fase 4-5]
│   │   │   ├── services/         # Casos de uso (subir factura, confirmar, exportar…)         [Fase 4+]
│   │   │   ├── pipeline/         # Obtención de texto: PyMuPDF (PDF digital) o Tesseract (OCR) [Fase 5]
│   │   │   ├── extraction/       # Esquema, evidencias, extractor por reglas, evaluación      [Fase 5]
│   │   │   │                     # (adaptadores Ollama, OpenAI y Gemini en la Fase 10)
│   │   │   └── worker.py         # Consumidor de la cola de procesamiento                   [Fase 5]
│   │   ├── tests/                # Pytest (unitarios + integración)
│   │   └── Dockerfile
│   └── web/                      # Frontend (Next.js 16, App Router)
│       ├── src/app/              # Rutas: (marketing), (auth), (app)/dashboard…
│       ├── src/components/       # ui/ (shadcn), brand/, providers/, componentes de dominio
│       ├── src/lib/              # Cliente del API, Supabase, utilidades, env validado
│       ├── e2e/                  # Playwright
│       └── Dockerfile
├── supabase/
│   ├── config.jsonc              # Configuración local de Supabase (Auth, Storage…)
│   ├── migrations/               # SQL versionado: tablas, índices, RLS            [Fase 2]
│   └── seed.sql                  # Categorías iniciales                            [Fase 2]
├── datasets/                     # Generador de facturas ficticias + resultados esperados [Fase 5]
├── docs/                         # Análisis, ADRs, diagrama ER, informes de métricas
├── .github/workflows/ci.yml      # Lint, tipos y tests en cada push
├── docker-compose.yml
└── .env.example
```

## 3. Modelo de base de datos

`users` es la tabla `auth.users` gestionada por Supabase Auth; el resto vive en el esquema `public`.

```mermaid
erDiagram
    AUTH_USERS ||--|| PROFILES : "1:1"
    AUTH_USERS ||--|| USER_SETTINGS : "1:1"
    AUTH_USERS ||--o{ ORGANIZATION_MEMBERS : pertenece
    ORGANIZATIONS ||--o{ ORGANIZATION_MEMBERS : tiene
    ORGANIZATIONS ||--o{ SUPPLIERS : ""
    ORGANIZATIONS ||--o{ CATEGORIES : "personalizadas"
    ORGANIZATIONS ||--o{ DOCUMENTS : ""
    ORGANIZATIONS ||--o{ INVOICES : ""
    ORGANIZATIONS ||--o{ AUDIT_LOGS : ""
    DOCUMENTS ||--o{ PROCESSING_JOBS : "intentos"
    PROCESSING_JOBS ||--o| EXTRACTION_RESULTS : produce
    DOCUMENTS ||--o| INVOICES : origina
    SUPPLIERS ||--o{ INVOICES : emite
    CATEGORIES ||--o{ INVOICES : clasifica
    INVOICES ||--o{ INVOICE_ITEMS : líneas
    INVOICES ||--o{ INVOICE_TAXES : "desglose IVA/IRPF"
    INVOICES ||--o{ VALIDATION_ALERTS : incidencias

    ORGANIZATIONS { uuid id PK  text name  text tax_id  bool is_demo  timestamptz created_at }
    ORGANIZATION_MEMBERS { uuid organization_id FK  uuid user_id FK  text role "owner|admin|member|viewer" }
    PROFILES { uuid id PK "= auth.users.id"  text full_name  uuid default_organization_id FK }
    USER_SETTINGS { uuid user_id PK  text theme  text ai_provider  bool external_ai_consent }
    SUPPLIERS { uuid id PK  uuid organization_id FK  text name  text tax_id  text iban  text address }
    CATEGORIES { uuid id PK  uuid organization_id FK "null = del sistema"  text name  text slug }
    DOCUMENTS { uuid id PK  uuid organization_id FK  text storage_path  text sha256  text mime_type  int size_bytes  int page_count }
    PROCESSING_JOBS { uuid id PK  uuid document_id FK  text status  int attempt  text error_code  timestamptz locked_at }
    EXTRACTION_RESULTS { uuid id PK  uuid job_id FK  text provider  jsonb data  jsonb evidence  text raw_text  numeric cost_eur }
    INVOICES { uuid id PK  uuid organization_id FK  text invoice_number  date issue_date  date due_date  numeric subtotal  numeric total  text status  text payment_status  text_arr tags  text notes }
    INVOICE_ITEMS { uuid id PK  uuid invoice_id FK  text description  numeric quantity  numeric unit_price  numeric discount  numeric line_total }
    INVOICE_TAXES { uuid id PK  uuid invoice_id FK  text kind "IVA|IRPF|RE"  numeric rate  numeric base  numeric amount }
    VALIDATION_ALERTS { uuid id PK  uuid invoice_id FK  text code  text severity  text message  bool resolved }
    AUDIT_LOGS { bigint id PK  uuid organization_id FK  uuid actor_id  text action  text entity  uuid entity_id  jsonb changes }
```

Detalles que se implementarán en la Fase 2:

- **Restricciones:** `UNIQUE (organization_id, supplier_id, invoice_number)` (detecta números repetidos); `UNIQUE (organization_id, sha256)` en `documents` (documento idéntico); `CHECK (total >= 0)`, `CHECK (rate BETWEEN 0 AND 100)`; enumeraciones como `CHECK … IN (…)` o tipos `ENUM`.
- **Índices:** `(organization_id, issue_date DESC)`, `(organization_id, payment_status, due_date)`, `(organization_id, supplier_id)`, índice parcial para trabajos pendientes `WHERE status = 'queued'`, `pg_trgm` para búsqueda por texto.
- **RLS:** cada tabla de negocio habilita RLS con la política `organization_id IN (SELECT organization_id FROM organization_members WHERE user_id = auth.uid())`, envuelta en una función `SECURITY DEFINER` estable para que sea eficiente.
- **Auditoría:** `audit_logs` es de solo inserción (sin políticas de UPDATE/DELETE).
- **Fechas:** `created_at`/`updated_at` con `timestamptz` y *trigger* de actualización.
- **Borrado de cuenta (RGPD):** `ON DELETE CASCADE` desde la organización + borrado de objetos en Storage desde el servicio.

## 4. Flujo de procesamiento de facturas

```mermaid
sequenceDiagram
    actor U as Usuario
    participant W as Web
    participant A as API
    participant S as Storage
    participant Q as processing_jobs
    participant K as Worker
    U->>W: Arrastra PDF/JPG/PNG
    W->>W: Valida extensión y tamaño
    W->>A: POST /v1/documents (binario en streaming, vía route handler de Next)
    A->>A: Valida tamaño, firma real del archivo (magic bytes), nº de páginas, SHA-256
    A->>S: Guarda en bucket privado org/<id>/<uuid>
    A->>Q: Crea trabajo "queued"
    A-->>W: 201 Created + id (+ aviso si es un duplicado)
    K->>Q: Reserva trabajo (SKIP LOCKED)
    K->>S: Descarga documento
    alt PDF con texto seleccionable
        K->>K: PyMuPDF extrae texto (con posiciones)
    else Imagen o PDF escaneado
        K->>K: Rasteriza y aplica Tesseract (spa)
    end
    K->>K: Extractor (reglas hoy; LLM opcional en Fase 10) → JSON validado con Pydantic + evidencias
    K->>K: enforce_evidence: descarta valores sin línea de origen en el texto
    K->>Q: Guarda extraction_results, borrador de la factura → "pendiente de revisión"
    Note over K,Q: Fallo permanente (ilegible, sin OCR) → "failed"<br/>Fallo temporal → reintento a los 30/60/120 s
    W->>A: Consulta estado (refresco cada 3 s mientras hay documentos en cola)
    K->>Q: Calcula y guarda las alertas (validación determinista con Decimal)
    U->>W: Abre la revisión: documento (imágenes de página) + formulario con el origen de cada dato
    W->>A: POST /v1/invoices/{id}/check al escribir (sin guardar) → alertas en vivo
    U->>W: Corrige, reconoce los avisos y confirma
    W->>A: POST /v1/invoices/{id}/validate (con expected_updated_at)
    A->>A: Revalida (errores → 422, avisos sin reconocer → 409), crea/vincula proveedor, confirma, audita
```

Reglas de la extracción:

- El resultado se valida contra un esquema Pydantic estricto. Lo que no aparece en el documento es `null`.
- Cada campo guarda su **evidencia** (línea de texto original y página). Un valor solo se conserva si esa línea aparece literalmente en el texto del documento **y** el valor está en ella (el importe, la fecha, el NIF…). Se aplica a cualquier extractor, también a las reglas.
- El texto de la factura se trata como **datos no confiables**: se envía al modelo delimitado, con instrucciones de sistema que prohíben seguir órdenes del documento, sin herramientas y con salida restringida a JSON.
- No se muestran "probabilidades de acierto". Se indica el **origen** del dato (texto directo, OCR, reglas, IA) y las **comprobaciones superadas o fallidas**, que sí son verificables.

## 5. Dependencias

| Capa | Paquete | Uso | Licencia / coste |
|---|---|---|---|
| Web | next 16, react 19, typescript | Framework | MIT · gratis |
| Web | tailwindcss 4, shadcn/ui (Radix), lucide-react | UI accesible | MIT · gratis |
| Web | next-themes, zod | Modo oscuro, validación | MIT |
| Web | @supabase/ssr, @supabase/supabase-js | Sesión | MIT · Fase 2 |
| Web | sonner, react-dropzone | Avisos, zona de subida | MIT · Fases 3-4 |
| Web | recharts, pdfjs (react-pdf) | Gráficas, visor | MIT/Apache · Fases 6-8 |
| Web | @playwright/test, prettier, eslint | Calidad | Apache/MIT |
| API | fastapi, uvicorn, pydantic, pydantic-settings | API | MIT/BSD |
| API | sqlalchemy 2 (async), asyncpg | Acceso a PostgreSQL | MIT/Apache |
| API | pyjwt[crypto] | Verificación de JWT de Supabase (JWKS) | MIT · Fase 2 |
| API | pymupdf | Validación y nº de páginas (Fase 4); texto y renderizado (Fase 5) | **AGPL-3.0** · ver riesgos |
| API | pytesseract 0.3 + Tesseract 5 (`tesseract-ocr-spa`) | OCR local, en la imagen Docker | Apache-2.0 · Fase 5 |
| API | pillow | Validación de imágenes (Fase 4) y preprocesado para OCR. La firma de archivos se comprueba con código propio (3 formatos), sin dependencia extra | MIT-CMU |
| API | openpyxl, reportlab | Excel, PDF | MIT/BSD · Fase 9 |
| API | httpx2 | JWKS, Supabase Storage (Fase 4), Ollama/OpenAI/Gemini (Fase 10) | BSD |
| API | pytest, ruff, mypy | Calidad | MIT |
| Infra | Supabase CLI, Docker | Entorno local | Apache/gratis |

## 6. Plan de implementación

Cada fase termina con: tests ejecutados, verificación manual, lista de archivos, decisiones, comandos y tareas pendientes.

| Fase | Contenido | MVP |
|---|---|---|
| 1 | Repositorio, entorno, API base, frontend base, Docker, CI | ✔ |
| 2 | Migraciones SQL (todas las tablas, índices, RLS), Auth (registro, login, verificación, recuperación), verificación JWT en la API, aislamiento probado | ✔ |
| 3 | Landing, layout de aplicación con menú lateral plegable, navegación, estados vacíos, notificaciones | ✔ |
| 4 | Subida múltiple con progreso, validación doble, Storage privado, URLs firmadas, historial | ✔ |
| 5 | Worker, PyMuPDF, Tesseract, extractor por reglas, esquema JSON, evidencias, dataset de evaluación | ✔ |
| 6 | Pantalla de revisión (visor + formulario), validaciones y alertas, confirmación | ✔ |
| 7 | Tabla de facturas (búsqueda, filtros, orden, paginación, selección, etiquetas, notas, historial), proveedores y categorías | ✔ |
| 8 | Dashboard con KPIs y gráficas reales, filtros | ✔ |
| 9 | Exportación CSV, Excel, JSON, PDF (protección contra inyección de fórmulas) | ✔ (post-MVP) |
| 10 | Adaptadores Ollama, OpenAI, Gemini; límites de consumo, costes, consentimiento | ✔ (post-MVP) |
| 11 | Asistente conversacional con funciones controladas (sin SQL libre) y referencias | ✔ (post-MVP) |
| 12 | Endurecimiento: rate limiting, CSP, revisión de seguridad, rendimiento, documentación | ✔ (post-MVP) |
| 13 | Modo demo aislado (50 facturas, 15 proveedores, PDFs generados), despliegue | ✔ (post-MVP) |

## 7. Estimación de costes

**Desarrollo y uso local: 0 €.** Todo el stack es de código abierto y se ejecuta en local.

| Servicio | Gratis | De pago (aprox., verificar precios vigentes) |
|---|---|---|
| Supabase | Local ilimitado; nube: plan gratuito (500 MB BD, 1 GB Storage, se pausa por inactividad) | Pro ≈ 25 $/mes |
| Hosting web | Vercel Hobby (uso no comercial) / Cloudflare | Vercel Pro ≈ 20 $/mes |
| Hosting API + worker | Contenedor local; Render/Fly con capa gratuita limitada | VPS de 2 GB ≈ 5–7 €/mes (Hetzner) — suficiente para Tesseract |
| OCR | Tesseract (local) | — |
| IA | Reglas (local) · Ollama (local, requiere ~8 GB RAM para un modelo de 7-8B) | OpenAI/Gemini: céntimos de euro por factura con modelos pequeños; se registrará el coste por llamada y habrá límite mensual configurable |

No se contratará ni activará ningún servicio de pago.

**Actualización Fase 13.** Precios revisados para la [guía de despliegue](despliegue.md): Supabase Pro 25 $/mes (Free: 0 $); Hetzner CX23 unos 5,49 €/mes + 0,50 € de IPv4 sin IVA tras la subida de junio de 2026. El despliegue documentado (Supabase Free + VPS + Caddy) cuesta unos 6 €/mes; en local, 0 €.

**Precios de las APIs de IA (consultados en diciembre de 2026, Fase 10).** Las fuentes consultadas no coinciden entre sí, así que solo se da un orden de magnitud. Los modelos pequeños de OpenAI y los Flash de Gemini cuestan del orden de 0,25–1,50 $ por millón de tokens de entrada y 2–7,50 $ por millón de salida. Una factura típica (unos 2.000 tokens de entrada y 500 de salida) cuesta entre 0,1 y 0,7 céntimos. Comprueba los precios vigentes en las páginas oficiales ([OpenAI](https://developers.openai.com/api/docs/pricing), [Gemini](https://ai.google.dev/gemini-api/docs/pricing)) y ponlos en `OPENAI_EUR_PER_MTOK_*` / `GEMINI_EUR_PER_MTOK_*`. Sin precios, el servidor no ofrece esos proveedores. **Alternativa gratuita:** reglas (por defecto) u Ollama en local.

## 8. Riesgos y limitaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| **PyMuPDF es AGPL-3.0.** Si se ofrece Finesba como SaaS comercial, la AGPL obliga a publicar el código fuente del servicio, o a comprar licencia comercial a Artifex. | Alto para la comercialización | Aislado detrás de una interfaz `PdfReader`; sustituible por `pypdfium2` (Apache/BSD) sin tocar el resto. Decidir antes de comercializar. |
| Precisión de reglas/OCR limitada en facturas con formatos variados o escaneos de baja calidad | Medio | Revisión humana obligatoria, evidencias por campo, dataset de evaluación con métricas por campo, IA opcional |
| La salida de un LLM puede contener datos inventados | Alto | Esquema estricto, verificación de evidencias contra el texto, cálculos deterministas, revisión humana |
| Inyección de instrucciones dentro de facturas | Medio | Texto delimitado como datos, sin herramientas en la extracción, salida solo JSON validado |
| Archivos maliciosos (PDF con JavaScript, bombas de descompresión, imágenes gigantes) | Alto | Validación de *magic bytes*, límites de tamaño, páginas y píxeles (`Image.MAX_IMAGE_PIXELS`), procesamiento en worker con tiempo máximo, nunca se ejecuta contenido |
| RGPD: las facturas contienen datos personales | Alto | Almacenamiento privado, URLs firmadas de corta duración, borrado de cuenta en cascada, sin envío a terceros sin consentimiento explícito. **No se afirma cumplimiento normativo sin evaluación específica.** |
| Supabase gratuito en la nube se pausa por inactividad | Bajo (portfolio) | Documentado; el modo demo funciona también en local |

## 9. Criterios de aceptación del MVP (Fases 1-8)

1. Un usuario puede registrarse, verificar su correo, iniciar y cerrar sesión, recuperar la contraseña y eliminar su cuenta.
2. Un usuario **no puede** leer, modificar ni descargar datos de otra organización (probado con tests de integración contra la API y contra RLS).
3. Se pueden subir varios PDF/JPG/PNG a la vez; los archivos no válidos (formato falso, tamaño excesivo, PDF corrupto) se rechazan en frontend y backend con mensajes claros.
4. Un PDF con texto se procesa sin OCR; una imagen o PDF escaneado se procesa con Tesseract. Todo funciona sin ninguna clave de API.
5. La extracción devuelve un JSON validado con `null` en los campos ausentes y evidencias para los presentes.
6. El dataset de evaluación (≥ 20 facturas ficticias con resultados esperados) produce un informe de precisión por campo generado por un test real.
7. La pantalla de revisión muestra el documento (zoom, páginas, rotación) junto al formulario editable, resalta los campos a revisar y permite guardar, confirmar y reprocesar.
8. Se detectan: documento duplicado (hash), número repetido por proveedor, descuadre base + IVA − retención ≠ total, IVA mal calculado, NIF/CIF inválido, campos obligatorios ausentes y facturas vencidas.
9. La lista de facturas permite buscar, filtrar, ordenar, paginar, editar, eliminar con confirmación y descargar el original.
10. El dashboard muestra KPIs y gráficas calculados en la base de datos con datos reales del usuario.
11. La interfaz funciona en móvil y escritorio, en modo claro y oscuro, y es navegable con teclado.
12. `pytest`, `ruff`, `mypy`, `eslint`, `tsc` y Playwright pasan en CI.
