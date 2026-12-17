# Finesba

**Convierte tus facturas en información útil, automáticamente.**

Finesba es una aplicación web SaaS que extrae, valida y analiza facturas mediante OCR e inteligencia artificial. Está pensada para autónomos, pequeñas empresas y departamentos administrativos en España: interfaz en español, importes en euros y validaciones fiscales españolas (NIF/CIF, IVA, IRPF).

> **Estado:** en desarrollo. Fase 1 de 13 terminada (arquitectura y entorno). Consulta [Estado del proyecto](#estado-del-proyecto) para ver qué funciona de verdad hoy.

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
- Tesseract 5 con idioma español, solo si ejecutas el OCR fuera de Docker (a partir de la Fase 5)

## Instalación y ejecución en local

```bash
# 1. Variables de entorno
cp .env.example .env
cp .env.example apps/web/.env.local

# 2. API
cd apps/api
python -m venv .venv
.venv/Scripts/activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
uvicorn app.main:app --reload --port 8000

# 3. Frontend (en otra terminal)
cd apps/web
pnpm install
pnpm dev                        # http://localhost:3000
```

La API funciona sin base de datos en desarrollo (el estado de PostgreSQL aparece como «Desactivado»). A partir de la Fase 2:

```bash
npx supabase start              # levanta PostgreSQL, Auth, Storage y Mailpit en Docker
npx supabase status             # muestra URLs y claves locales para el .env
```

Correos de verificación en local: Mailpit en http://127.0.0.1:54324.

### Con Docker

```bash
docker compose up --build       # API en :8000 y web en :3000
```

La base de datos la sigue proporcionando `npx supabase start`; los contenedores se conectan a ella mediante `host.docker.internal`.

## Variables de entorno

Ver [.env.example](.env.example). Resumen:

| Variable | Dónde | Descripción |
|---|---|---|
| `ENVIRONMENT` | API | `development`, `test` o `production` (en producción exige `DATABASE_URL` y prohíbe CORS `*`) |
| `LOG_LEVEL` | API | Nivel de log (JSON estructurado) |
| `CORS_ORIGINS` | API | Orígenes permitidos, separados por comas |
| `DATABASE_URL` | API | Conexión a PostgreSQL; opcional en desarrollo |
| `API_INTERNAL_URL` | Web (servidor) | URL del API vista por Next.js; nunca llega al navegador |
| `NEXT_PUBLIC_SUPABASE_URL` / `_PUBLISHABLE_KEY` | Web | Valores públicos de Supabase (Fase 2) |

## API

Con la API en marcha y `ENVIRONMENT` distinto de `production`:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

Endpoints actuales:

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health/live` | El proceso está vivo |
| GET | `/health/ready` | Estado de dependencias (PostgreSQL). Devuelve 503 si alguna falla |

Todos los errores siguen el formato `{"error": {"code", "message", "request_id", "details?"}}` y toda respuesta incluye `X-Request-ID` y cabeceras de seguridad.

## Pruebas

```bash
# API
cd apps/api
pytest -q                       # tests unitarios e integración
ruff check . && ruff format --check . && mypy app tests

# Web
cd apps/web
pnpm lint && pnpm format:check && pnpm typecheck && pnpm build
pnpm exec playwright install chromium   # solo la primera vez
pnpm test:e2e                   # requiere la API en marcha en :8000
```

## Estado del proyecto

| Fase | Estado |
|---|---|
| 1 · Arquitectura, repositorio y entorno | Terminada |
| 2 · Base de datos y autenticación | Pendiente |
| 3 – 13 | Pendientes (ver [plan](docs/ANALISIS.md#6-plan-de-implementación)) |

**Funciona hoy:** API con configuración validada, errores centralizados, logging JSON, cabeceras de seguridad, trazabilidad por petición y comprobaciones de salud; frontend con tema propio claro/oscuro que consulta el estado real del API.

## Limitaciones actuales

- Aún no hay autenticación, base de datos ni procesamiento de facturas (Fases 2-5).
- Las imágenes Docker están definidas pero no se han construido todavía en este equipo (Docker Desktop no estaba en ejecución).
- PyMuPDF tiene licencia AGPL-3.0: ver [riesgos](docs/ANALISIS.md#8-riesgos-y-limitaciones) antes de comercializar.

## Despliegue

Se documentará en la Fase 13. Opción prevista de coste cero o bajo: Supabase (plan gratuito), frontend en Vercel/Cloudflare y API + worker en un contenedor (VPS pequeño o servicio con capa gratuita).

## Privacidad

Finesba se diseña siguiendo principios del RGPD (minimización, almacenamiento privado, borrado de cuenta, sin envío a terceros sin consentimiento). Esto **no** equivale a una certificación de cumplimiento: requiere una evaluación específica.
