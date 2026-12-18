# Fase 12 · Endurecimiento y seguridad: qué se ha hecho y por qué

Esta fase repasa la aplicación entera con mentalidad de atacante, añade las defensas que faltaban y mide el rendimiento con un volumen realista. **No es una auditoría de seguridad externa**, ni sustituye a una.

## Defensas por amenaza

| Amenaza | Defensa | Dónde |
|---|---|---|
| Ver datos de otra cuenta | RLS en todas las tablas de negocio. El API usa la sesión del usuario, no la de administrador. Pruebas de aislamiento en cada fase | `supabase/migrations`, `tests/integration/test_isolation.py` |
| Tokens falsificados | JWT verificados con las claves públicas de Supabase. Algoritmos permitidos fijos (nunca `none` ni HS256), emisor, audiencia y rol `authenticated` obligatorios | `app/core/security.py` |
| Abuso de la caché de claves (forzar descargas) | Como mucho una descarga de claves cada pocos segundos, aunque lleguen tokens con identificadores inventados | `JwksCache` |
| Robo de sesión por XSS | Cookies de sesión `httpOnly`, `SameSite=Lax` y `Secure` en producción. El navegador nunca recibe tokens. **CSP nueva** | `cookie-options.ts`, `next.config.ts` |
| Cargar código o recursos de terceros | **CSP nueva**: todo `'self'`; sin `object`, sin `iframe`; `base-uri`, `form-action` y `frame-ancestors` restringidos | `next.config.ts` |
| Clickjacking | `frame-ancestors 'none'` y `X-Frame-Options: DENY` en la web y en el API | ambos |
| Abuso por volumen (fuerza bruta, scraping, gasto de CPU) | **Límite de peticiones nuevo** por usuario: general (600/min) y por categoría costosa (subir 60, exportar 20, asistente 30). 429 con `Retry-After` | `app/core/rate_limit.py` |
| Peticiones gigantes (memoria) | **Tope de cuerpo JSON nuevo** (1 MiB), también para cuerpos sin `Content-Length`. Las subidas tienen su propio límite (15 MiB, firma real del archivo, páginas y píxeles) | `app/core/middleware.py`, `documents.py` |
| Archivos maliciosos | Se valida el contenido real (no la extensión), número de páginas y píxeles. Se guardan en un bucket privado y se descargan con URL firmada de 2 minutos | `app/domain/files.py` |
| Inyección SQL | Solo SQLAlchemy con parámetros; ninguna consulta se construye con cadenas (revisado con búsqueda en el código). El asistente usa funciones fijas | todo el API |
| Inyección de fórmulas en Excel/CSV | Prefijo `'` y celdas de texto | `app/exports/formats.py` |
| Instrucciones dentro de las facturas | Delimitadores, esquema estricto, evidencia por línea y revisión humana | Fase 10 |
| Redirecciones abiertas | `?next=` solo admite rutas internas | `lib/auth/redirect.ts` |
| CSRF | Las Server Actions de Next.js comprueban el origen; las cookies son `SameSite=Lax`; el API solo acepta `Authorization: Bearer` (no cookies) | Next.js, `deps.py` |
| Fugas en los registros | Sin cuerpos, sin parámetros de consulta, sin preguntas al asistente ni claves. Se ha comprobado buscando correos y la clave falsa en los registros de la E2E: 0 apariciones | `middleware.py` |
| Fugas en los errores | Respuesta común sin trazas (`{"error": {code, message, request_id}}`). Documentación del API desactivada en producción | `app/core/errors.py`, `main.py` |
| Dependencias vulnerables | **Nuevo en la CI**: `pip-audit` y `pnpm audit --prod --audit-level high`. Hoy: 0 vulnerabilidades conocidas en ambos | `.github/workflows/ci.yml` |

## CSP: la decisión del `'unsafe-inline'`

Next.js mete los datos de React en la página con `<script>` en línea. Para permitirlos sin `'unsafe-inline'` hace falta un *nonce* distinto en cada petición, y eso obliga a renderizar cada página en cada petición: se pierde el prerender parcial (la landing y los esqueletos de carga dejan de ser estáticos). Se ha elegido una CSP estática que:

- **prohíbe cualquier origen externo** (scripts, imágenes, conexiones, fuentes, formularios e iframes);
- solo permite scripts en línea, y no `eval` (este solo en desarrollo, para la recarga en caliente).

El riesgo restante (un XSS que inyecte un script en línea) lo mitigan que React escapa todo lo que muestra, que no hay `dangerouslySetInnerHTML` con datos del usuario (solo el CSS fijo de los gráficos) y que las cookies son `httpOnly`. La E2E comprueba que un recurso externo se bloquea y que las pantallas principales funcionan sin infracciones.

## Límite de peticiones: cubo de fichas

Cada usuario tiene un «cubo» por categoría con tantas fichas como su límite por minuto. Cada petición gasta una ficha y las fichas se reponen de forma continua (p. ej. 1 por segundo con 60/min). Permite ráfagas cortas, como abrir varias pestañas, y frena el abuso sostenido.

**Limitación:** el estado está en la memoria del proceso. Con varias réplicas, cada una cuenta por su lado y haría falta Redis. El inicio de sesión lo limita Supabase Auth, no este código.

## Rendimiento (medido)

Cuenta temporal con 5.000 facturas, 15 proveedores y su IVA, contra el API en local (este equipo, con Supabase en Docker). Tiempos en milisegundos (mediana de 7 peticiones; 3 en las exportaciones):

| Petición | Mediana | Máx. |
|---|---|---|
| Listado de facturas (primera página) | 25 | 436 (primera petición, en frío) |
| Búsqueda por texto | 33 | 42 |
| Vencidas ordenadas por importe | 22 | 60 |
| Dashboard | 65 | 104 |
| Proveedores | 17 | 38 |
| Asistente (4 preguntas distintas) | 21–29 | 56 |
| Exportar CSV (5.000 filas) | 510 | 551 |
| Exportar Excel (5.000 filas) | 2.313 | 2.401 |

**Fallo encontrado y corregido:** el archivo de exportación se generaba dentro del bucle de eventos del API, así que un Excel grande dejaba sin respuesta a todos los usuarios durante esos segundos. Ahora se genera en un hilo. Durante un Excel de 5.000 filas, otras peticiones tardaron como máximo 994 ms. No es cero porque openpyxl es Python puro y compite por el intérprete (GIL). Para más volumen, la solución es una cola de exportaciones o un proceso aparte.

## Cómo comprobarlo

```bash
cd apps/api && pytest tests/test_hardening.py -q       # límites y tamaño
cd apps/api && pip-audit --skip-editable                 # dependencias de Python
cd apps/web && pnpm audit --prod                         # dependencias de la web
cd apps/web && E2E_PORT=3123 pnpm test:e2e security      # cabeceras y CSP
curl -sI http://localhost:3000 | grep -i content-security-policy
```

## Preguntas típicas de entrevista

- **¿Cómo implementarías un rate limit?** Con un cubo de fichas por usuario y categoría, 429 con `Retry-After` y la clave del usuario autenticado (no la IP, que detrás de un proxy es compartida). En memoria para una instancia y en Redis para varias.
- **¿Qué es una CSP y por qué `'unsafe-inline'`?** Es una lista de orígenes permitidos para cada tipo de recurso. Hay que elegir entre nonces (más estricta, pero cada página se renderiza en cada petición) y una política estática (mejor rendimiento, con scripts en línea permitidos); aquí se compensa sin orígenes externos y con cookies `httpOnly`.
- **¿Por qué bloquear el bucle de eventos es grave en FastAPI?** Porque un solo proceso atiende a todos con un único hilo de eventos. Una tarea de CPU de 2 s congela a todos los usuarios 2 s. Se arregla con `asyncio.to_thread`, un proceso aparte o una cola.
- **¿Cómo sabes que tus registros no tienen datos personales?** Registrando solo metadatos (ruta sin parámetros, estado, duración, identificadores) y comprobándolo: buscando correos y claves en los registros de una ejecución E2E completa.
