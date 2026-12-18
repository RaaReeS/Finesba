# Fase 13 · Modo demostración y despliegue: qué se ha hecho y por qué

Objetivo: que cualquiera (una persona de selección, una empresa) pruebe Finesba **sin dar
ningún dato personal**, con datos ficticios claramente identificados, aislado de los
usuarios reales y con límites contra abusos y costes. Y dejar documentado cómo publicarlo.

## Recorrido

1. En la landing o en el acceso, «Probar la demo» envía un formulario a una *Server
   Action* (`lib/demo/actions.ts`).
2. La acción llama, desde el servidor de Next.js, a `POST /v1/demo/sessions` con la IP del
   visitante en `X-Client-IP`.
3. El API comprueba los límites, crea un usuario en Supabase Auth con la API de
   administración (correo `demo-<aleatorio>@demo.finesba.test`, contraseña aleatoria,
   ya confirmado) y carga los datos ficticios en **su propia organización**.
4. La acción inicia sesión con esas credenciales (`signInWithPassword`) y redirige al
   panel. **Las credenciales nunca llegan al navegador**: solo la cookie de sesión
   `httpOnly`, como en un inicio de sesión normal.
5. Mientras tanto, el worker lee las 8 facturas «por revisar» con el procesamiento real.
6. A las 24 horas, el worker borra la cuenta, sus datos y sus archivos.

## Los datos (`app/demo/data.py`)

- **15 proveedores** de 11 categorías con nombres que se ven ficticios («Alquileres Demo
  Centro S.L.», «Telecomunicaciones Ficticias Norte S.A.»), direcciones inventadas
  («C/ Inventada 12») y **CIF e IBAN con dígitos de control válidos** pero generados al
  azar (si no, la validación los marcaría todos como erróneos y la demo enseñaría alertas
  falsas).
- **42 facturas confirmadas** repartidas en **12 meses** (alquiler mensual, teléfono y
  luz bimestrales, gestoría trimestral, compras sueltas), con IVA del 21 %, 10 %, exentas
  y con retención de IRPF. Pagadas, pendientes y vencidas.
- **8 facturas por revisar con errores intencionados**, que pasan por el worker real:

| Error | Qué detecta Finesba |
|---|---|
| El total impreso no cuadra (+10 €) | `totals_mismatch` |
| CIF impreso con el dígito de control mal | el extractor lo descarta, y sin CIF válido tampoco localiza al emisor → `missing_supplier_tax_id` y `missing_supplier` |
| IBAN distinto al de sus facturas anteriores | `iban_changed` |
| Mismo número que una factura ya confirmada | `possible_duplicate` |
| IVA del 18 % | `unusual_vat_rate` |
| El mismo PDF que una factura ya confirmada | `possible_duplicate` (y `due_date_passed`, porque es de hace semanas) |
| Dos facturas correctas | se confirman sin avisos |

- **Determinista**: un `random.Random` con semilla fija. Las fechas se calculan desde
  «hoy», así que la demo siempre tiene datos del último año. Las pruebas lo comprueban
  para varias fechas, incluido un 29 de febrero.
- Las 42 confirmadas se insertan ya confirmadas, no pasan por la lectura, para que el
  panel tenga datos al instante. Las 8 por revisar sí pasan por el pipeline: así la demo
  enseña la lectura y las comprobaciones de verdad, no una simulación.

## Los PDF (`app/demo/pdf.py`)

Se generan con PyMuPDF con la misma maquetación «clásica» del dataset de evaluación (la
que las reglas leen bien). Cada PDF lleva al pie «Documento ficticio generado para la
demostración de Finesba. No es una factura real.» y el título de metadatos lo dice
también. Cada línea de IVA o IRPF indica su base («IVA 21% sobre 116,00 €») para que las reglas
la lean. Una prueba comprueba que el extractor lee número, fecha, emisor, CIF, base y
total de **todos** los PDF de la demo, y la de integración, que cada factura por revisar
da **exactamente** las alertas previstas.

Hacer esa comprobación exacta destapó un fallo real del extractor: el filtro que descarta
líneas de teléfono (`^tel`) también descartaba cualquier nombre que empezara por «Tel…»
(«Telecomunicaciones Ficticias Norte S.A.»). Ahora solo descarta `tel`, `telf`, `telefono`
y `tfno` como palabras; la evaluación sobre el dataset da el mismo resultado.

## Aislamiento

- No hay una «cuenta demo compartida»: cada visitante tiene **su propio usuario y su
  organización**, con la misma RLS que cualquier cuenta. Un visitante no puede ver ni
  estropear lo de otro, y la demo no ve datos reales (lo comprueba una prueba).
- La organización está marcada (`is_demo`, `demo_expires_at`). Una restricción de la base
  de datos obliga a que vayan juntas.
- La web muestra un aviso fijo en todas las páginas: datos ficticios, fecha de borrado y
  «No subas documentos reales».

## Límites contra abusos y costes

| Límite | Valor por defecto | Respuesta |
|---|---|---|
| Demos activas a la vez | 100 | 503 `demo_busy` |
| Altas por hora (total) | 30 | 429 `demo_rate_limited` + `Retry-After` |
| Altas por visitante y hora | 3 | 429 `demo_rate_limited` |
| Documentos por demo | 60 (50 propios + 10 subidos) | 403 `demo_restricted` |
| IA externa | Bloqueada: solo reglas | 403 `demo_restricted` al elegirla; el worker fuerza reglas |
| Duración | 24 h | Borrado automático |

- Los límites de alta se comprueban dentro de una transacción con un **bloqueo asesor**
  de PostgreSQL (`pg_advisory_xact_lock`): dos peticiones simultáneas no pueden pasar a
  la vez el último hueco, aunque haya varias réplicas del API.
- El visitante se identifica por su IP, pero **no se guarda la IP**: se guarda un HMAC
  con una clave del servidor (`demo_signups.client_hash`), que se borra a las 48 horas.
- La IA se bloquea en dos sitios (defensa en profundidad): al guardar la preferencia y en
  el worker, que en una organización demo usa siempre reglas aunque la preferencia
  dijera otra cosa.
- Si falla algo a mitad de la carga, se borra el usuario recién creado: no quedan
  cuentas a medias.

## Caducidad

El worker, cada minuto, busca organizaciones demo caducadas y reutiliza el borrado de
cuenta que ya existía (`private.delete_user_account` + `purge_organization_files`): un
solo camino de borrado, ya probado, en vez de uno nuevo. La creación de una demo también
limpia caducadas, por si el worker estuviera parado.

## Despliegue

[docs/despliegue.md](despliegue.md) y [`deploy/`](../deploy): Supabase en la nube (Free) +
un VPS con `docker-compose.prod.yml` (web, API, worker y Caddy con HTTPS automático). Solo
Caddy publica puertos; el API queda en la red interna. Costes con fuentes: unos 6 €/mes,
o 0 € en local. **No se ha contratado nada**: el `docker-compose.prod.yml` se ha validado
con `docker compose config`, no desplegando de verdad.

## Pruebas (ejecutadas)

- Unitarias (7): cantidades y reparto para 4 fechas, identificadores válidos, nombres
  ficticios, errores intencionados y duplicados, lectura por reglas de todos los PDF.
- Integración (3), con la base de datos y Storage reales: demo completa procesada por el
  worker con sus alertas, IA bloqueada, aislamiento; límites (429, tope de documentos,
  demo desactivada → 503); caducidad que borra usuario, datos, archivos y credenciales.
- E2E (1): landing → «Probar la demo» → panel con el aviso, 8 por revisar, proveedores
  ficticios y la IA bloqueada en «Mi cuenta».

## Para explicarlo en una entrevista

- **«¿Por qué no una cuenta demo compartida con usuario y contraseña públicos?»** Porque
  cualquiera podría borrar o ensuciar los datos y el siguiente visitante vería el
  desorden, o contenido ofensivo. Con una cuenta por visitante, la RLS que ya protege a
  los usuarios reales aísla también las demos, sin código nuevo de permisos.
- **«¿Por qué las credenciales pasan por el servidor de la web?»** Para que el navegador
  solo reciba la cookie `httpOnly`, igual que en un inicio de sesión normal. Si el API
  devolviera la sesión al navegador, habría que guardarla en JavaScript.
- **«¿Cómo evitas que alguien cree 10.000 demos?»** Tres capas: por visitante, global por
  hora y total activas, con un bloqueo asesor para que sean exactas con concurrencia. Y
  todo caduca: el coste máximo está acotado (100 demos × 1,5 MB).
- **«¿Por qué datos deterministas?»** Para que las pruebas puedan afirmar cosas concretas
  y para que dos visitantes vean la misma demo. Las fechas son relativas a hoy para que
  nunca parezca abandonada.
- **«¿Por qué algunas facturas pasan por el pipeline real y otras no?»** Las 42
  confirmadas son contexto para el panel; las 8 con errores son lo que se quiere enseñar,
  y pasarlas por el worker real demuestra que las alertas no están preparadas a mano.
