# Despliegue

Guía para publicar Finesba con **Supabase en la nube** (base de datos, Auth y Storage) y
la web, el API y el worker en **un servidor propio** con Docker y HTTPS automático (Caddy).
Los archivos están en [`deploy/`](../deploy).

> Nada de esta guía activa un servicio de pago por sí solo. Los costes de abajo son
> aproximados, consultados en diciembre de 2026: compruébalos antes de contratar.

## Arquitectura en producción

```
Navegador ──HTTPS──► Caddy :443 ──► web (Next.js) ──red interna──► api (FastAPI)
                                         │                            │
                                         └──── Supabase Auth ◄────────┤
                                                                      ├─► Supabase Postgres
                                         worker (misma imagen) ───────┴─► Supabase Storage
```

- Solo Caddy publica puertos. El API **no** está en Internet: el navegador solo habla
  con la web (la CSP lo impone con `connect-src 'self'`) y la web llama al API por la red
  de Docker con el token de la sesión.
- Las claves secretas (`SUPABASE_SECRET_KEY`, claves de IA) solo las tienen el API y el
  worker. La web solo tiene la clave publicable.

## Costes aproximados

| Pieza | Opción gratuita | Opción de pago orientativa |
|---|---|---|
| Supabase | Plan Free: 0 $ (500 MB de base de datos; el proyecto se pausa tras 7 días sin actividad) | Plan Pro: 25 $/mes por organización |
| Servidor (web + API + worker) | Tu propio ordenador con `docker compose` (sin HTTPS público) | Hetzner CX23 (2 vCPU, 4 GB): unos 5,49 €/mes + 0,50 € de IPv4, sin IVA (precio tras la subida de junio de 2026) |
| Dominio | Sin dominio (solo en local) | Variable según la extensión: consulta tu registrador |
| HTTPS | Let's Encrypt vía Caddy: gratis | — |
| IA externa | Reglas u Ollama local: gratis | OpenAI / Gemini: por tokens, con el tope `AI_MONTHLY_BUDGET_EUR` (5 € por defecto) |

Fuentes: [precios de Supabase](https://supabase.com/pricing),
[límites del plan Free de Supabase (2026)](https://dev.to/mahdi_benrhouma_fe1c6005/supabase-free-tier-limits-in-2026-what-you-actually-get-and-when-you-will-hit-them-4mhe),
[Hetzner: ajuste de precios](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/),
[Hetzner CX23 tras junio de 2026](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/).

**Para una demo de portfolio**, la combinación Supabase Free + un VPS pequeño cuesta
unos 6 €/mes. Si no quieres pagar nada, enseña la demo en local (`docker compose up`).

## 1. Supabase

1. Crea un proyecto en [supabase.com](https://supabase.com) (región UE, p. ej. Frankfurt o
   Irlanda). Guarda la contraseña de la base de datos.
2. Aplica las migraciones y las categorías comunes desde tu ordenador:

   ```bash
   npx supabase login
   npx supabase link --project-ref TU-PROYECTO
   npx supabase db push            # crea tablas, RLS, funciones y el bucket privado
   psql "$DATABASE_URL" -f supabase/seed.sql   # categorías del sistema (solo una vez)
   ```

3. **Authentication → URL Configuration**: *Site URL* `https://TU-DOMINIO` y, en
   *Redirect URLs*, `https://TU-DOMINIO/auth/confirm`.
4. **Authentication → Email Templates**: copia las plantillas de
   [`supabase/templates/`](../supabase/templates) (usan `token_hash` y `/auth/confirm`).
5. **Correo**: el remitente integrado de Supabase está muy limitado y solo sirve para
   probar. Para registros reales configura un SMTP propio (*Authentication → SMTP*).
   Las cuentas demo no envían correos.
6. Copia de **Project Settings → API** la URL, la clave publicable y la secreta, y de
   **Connect → Session pooler** la cadena de conexión (puerto 5432; el modo *transaction*
   no admite las sentencias preparadas de asyncpg).

## 2. Servidor

1. Un VPS con Debian/Ubuntu y Docker ([instalación](https://docs.docker.com/engine/install/)).
   Abre solo los puertos 22, 80 y 443.
2. En tu DNS, un registro `A` (y `AAAA` si tienes IPv6) de tu dominio a la IP del VPS.
3. Clona el repositorio y crea la configuración:

   ```bash
   git clone https://github.com/TU-USUARIO/finesba.git && cd finesba
   cp deploy/.env.production.example deploy/.env.production
   nano deploy/.env.production     # dominio, claves de Supabase y DATABASE_URL
   chmod 600 deploy/.env.production
   ```

4. Arranca:

   ```bash
   docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.production up -d --build
   docker compose -f deploy/docker-compose.prod.yml logs -f caddy   # certificado HTTPS
   ```

5. Comprueba `https://TU-DOMINIO/estado` (base de datos y almacenamiento «Operativo»),
   regístrate y prueba la demo desde la landing.

## Actualizar

```bash
git pull
npx supabase db push      # desde tu ordenador, si hay migraciones nuevas
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.production up -d --build
```

El worker termina el documento en curso antes de pararse (`stop_grace_period: 60s`); si
lo cortan, otro lo retoma al cabo de `WORKER_STALE_AFTER_SECONDS`.

## Modo demostración en producción

- Activado por defecto (`DEMO_ENABLED=true`). Cada visitante recibe una cuenta temporal
  con 50 facturas ficticias que se borra (datos, archivos y usuario) a las 24 horas; lo
  hace el worker cada minuto.
- Límites: 100 demos activas, 30 altas por hora en total y 3 por visitante y hora
  (variables `DEMO_*`, ver `.env.example`). La demo nunca usa IA externa y admite como
  mucho 60 documentos.
- Cada demo ocupa 1,5 MB en Storage (50 PDF) y unos cientos de filas: 100 demos activas caben
  de sobra en el plan Free.
- El límite por visitante usa la IP que pone Caddy en `X-Forwarded-For`. Si pones otro
  proxy o una CDN delante, configura `trusted_proxies` en el Caddyfile o el límite
  contará a todos como un único visitante.

## Lista de comprobación de seguridad

- [ ] `deploy/.env.production` con permisos 600 y fuera de Git (está en `.gitignore`).
- [ ] La clave secreta de Supabase solo está en el servidor; si se filtra, rótala en el panel.
- [ ] Puertos abiertos: 22, 80 y 443. El 8000 del API no se publica.
- [ ] Copias de seguridad: comprueba qué copias incluye tu plan de Supabase y, además,
      haz `pg_dump "$DATABASE_URL"` periódicamente (Storage se copia aparte).
- [ ] Sin claves de IA salvo que quieras pagar por ellas, y con `AI_MONTHLY_BUDGET_EUR`.

## Limitaciones conocidas del despliegue

- Una sola réplica del API: el límite de peticiones vive en memoria (con varias réplicas
  haría falta Redis).
- PyMuPDF es AGPL-3.0: ofrecer el servicio públicamente obliga a publicar el código
  (este repositorio ya lo es) o a obtener una licencia comercial.
- Esta guía no se ha ejecutado contra un proyecto real de Supabase en la nube ni un VPS
  (no se ha contratado nada); se ha validado el `docker-compose.prod.yml` con
  `docker compose config` y las imágenes con el despliegue local.
