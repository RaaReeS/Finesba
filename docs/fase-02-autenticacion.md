# Fase 2 · Base de datos y autenticación: cómo funciona

Guía para entender, mantener y defender el código de esta fase.

## 1. El recorrido de una petición autenticada

```
Navegador ──cookie httpOnly──► Next.js (proxy.ts)
                                 │ 1. getClaims(): verifica el JWT y lo renueva si caducó
                                 │ 2. ¿ruta privada sin sesión? → /iniciar-sesion?next=…
                                 ▼
                              Server Component / Server Action
                                 │ 3. apiFetch(): añade "Authorization: Bearer <token>"
                                 ▼
                              FastAPI  (app/api/deps.py)
                                 │ 4. TokenVerifier: firma ES256 con la clave pública (JWKS),
                                 │    caducidad, emisor, audiencia y rol "authenticated"
                                 │ 5. user_session(): cada transacción ejecuta
                                 │    set_config('role','authenticated') + claims del JWT
                                 ▼
                              PostgreSQL
                                   6. RLS filtra cada fila con auth.uid()
```

Hay **tres comprobaciones independientes**: el proxy de Next.js (comodidad: redirige pronto), la API (autorización real) y PostgreSQL (RLS, última barrera). Si una falla, las otras siguen protegiendo los datos.

## 2. Archivos clave

| Archivo | Qué hace |
|---|---|
| `supabase/migrations/…_core_schema.sql` | Las 14 tablas de `public` (+ `auth.users`), tipos, índices, restricciones y triggers de `updated_at` |
| `supabase/migrations/…_row_level_security.sql` | Funciones `private.user_org_ids()` / `has_org_role()` y todas las políticas RLS |
| `supabase/migrations/…_accounts.sql` | Trigger de alta (`handle_new_user`) y función de baja (`delete_user_account`) |
| `supabase/migrations/…_storage.sql` | Bucket privado `documents` (15 MiB, PDF/JPG/PNG) |
| `apps/api/app/core/security.py` | `JwksCache` y `TokenVerifier` |
| `apps/api/app/db/session.py` | `user_session()` (con RLS) y `admin_session()` (privilegiada) |
| `apps/api/app/services/accounts.py` | Casos de uso: ver, actualizar y eliminar la cuenta |
| `apps/web/src/proxy.ts` + `lib/supabase/proxy.ts` | Renovación de sesión y rutas protegidas |
| `apps/web/src/app/(auth)/actions.ts` | Server Actions: login, registro, recuperación, reenvío |
| `apps/web/src/app/auth/confirm/route.ts` | Destino de los enlaces de los correos |

## 3. Decisiones que conviene saber explicar

### ¿Por qué la API ejecuta las consultas con el rol `authenticated` y no como `postgres`?

El usuario `postgres` ignora RLS. Si la API consultara siempre con él, todo el aislamiento dependería de que cada consulta del código tuviera el `WHERE organization_id = …` correcto. Con `user_session()`, aunque un desarrollador olvide ese filtro, PostgreSQL solo devuelve filas del usuario.

El contexto se fija en el evento `after_begin` de SQLAlchemy, no una sola vez: tras un `commit()` empieza otra transacción y las variables `SET LOCAL` se pierden. El test `test_user_session_runs_as_authenticated_even_after_commit` lo demuestra.

### ¿Por qué JWKS y no el secreto JWT?

Supabase firma con una clave privada ES256 y publica la pública. La API solo puede **verificar**, nunca **emitir** tokens: si alguien robara la configuración de la API, no podría fabricar sesiones. Además se rechazan explícitamente `HS256` (ataque de confusión de algoritmos) y `alg: none`, y la recarga de claves está limitada a una vez cada 30 s para que tokens con `kid` aleatorios no provoquen descargas continuas.

### ¿Por qué `organization_id` también en las tablas hijas?

`invoice_items` podría obtener la organización a través de `invoices`, pero:

1. Las políticas RLS son simples y rápidas (sin JOIN por fila).
2. La FK compuesta `(invoice_id, organization_id) → invoices(id, organization_id)` garantiza que nunca difieren: un registro no puede "saltar" de empresa.

### ¿Por qué un admin no puede hacerse owner?

La política de `organization_members` impide asignar el rol `owner` o modificar a un owner salvo que quien lo haga sea owner. Sin esa condición, `for all … using (es admin)` permitiría a un admin ascenderse a sí mismo. Lo prueba `test_admin_cannot_escalate_to_owner`.

### ¿Por qué el borrado de cuenta es una función SQL?

Borrar organizaciones, datos en cascada y el usuario de `auth.users` debe ser **atómico**: o todo o nada. Una función en una sola transacción lo garantiza. Si el usuario es el único owner de una organización con más miembros, se niega (409) para no dejar a otros sin acceso.

### ¿Por qué cookies `httpOnly`?

Por defecto, `@supabase/ssr` crea cookies legibles por JavaScript porque el cliente del navegador las necesita. Finesba nunca usa ese cliente: todo pasa por Server Actions. Así se pueden marcar `httpOnly` y un XSS no podría robar la sesión. El test E2E `las cookies de sesión no son accesibles desde JavaScript` lo comprueba.

### ¿Por qué los correos usan `token_hash` en lugar del enlace por defecto?

El flujo por defecto (PKCE) necesita un valor guardado en el navegador donde se hizo el registro: si el usuario abre el correo en el móvil, falla. Con `token_hash`, `/auth/confirm` verifica el token en el servidor y funciona en cualquier dispositivo. Las plantillas están en `supabase/templates/` y en español.

### Mensajes que no revelan información

- Login fallido: siempre "Correo o contraseña incorrectos", nunca "este correo no existe".
- Registro con un correo existente y recuperación de contraseña: el mismo mensaje en todos los casos.
- `?next=` tras el login solo acepta rutas internas (`safeNextPath`): `//evil.com` se ignora.

## 4. Problemas reales encontrados y resueltos durante la fase

| Problema | Causa | Solución |
|---|---|---|
| Error "`Date.now()` while prerendering" en `/panel` | El cliente de Supabase lee la hora al inicializarse; Next.js 16 con Cache Components exige declararlo | `await io()` antes de crear el cliente (`lib/supabase/server.ts`) |
| En Docker, los enlaces de confirmación redirigían a `0.0.0.0` | `request.url` contiene la dirección interna del contenedor | Las redirecciones se construyen con `SITE_URL` |
| El build fallaría en Docker por falta de variables | `env.ts` validaba al importar | Validación perezosa (`serverEnv()`) en la primera petición |
| Puertos de Supabase ocupados | Otro proyecto Supabase local usa 543xx | Finesba usa la serie 553xx |

## 5. Cómo extender

- **Nueva tabla de negocio:** añade `organization_id uuid not null`, la FK compuesta si tiene padre, `enable row level security` y las cuatro políticas (ver el bucle `do $$ … $$` de la migración de RLS). Crea un test en `tests/integration/test_isolation.py`.
- **Nuevo endpoint protegido:** declara `user: CurrentUser, session: UserSession` como parámetros; RLS se aplica automáticamente.
- **Nueva página privada:** añádela dentro de `src/app/(app)/` y su prefijo en `PROTECTED_PREFIXES` (`lib/supabase/proxy.ts`).
