# Fase 4 · Subida y almacenamiento de documentos: cómo funciona

## Recorrido de un archivo

```mermaid
sequenceDiagram
    actor U as Usuario
    participant B as Navegador (Uploader)
    participant N as Next.js · /api/documentos
    participant A as FastAPI · /v1/documents
    participant S as Supabase Storage
    participant P as PostgreSQL
    U->>B: Arrastra o selecciona archivos
    B->>B: Extensión, tamaño y nº de archivos (solo para avisar antes)
    B->>N: XHR con el archivo en binario + X-Filename (3 a la vez, con progreso)
    N->>N: Mismo origen (CSRF), Content-Length ≤ 15 MB
    N->>A: Reenvía el cuerpo en streaming + token del usuario
    A->>A: Lee como máximo 15 MB · firma real · PyMuPDF / Pillow · SHA-256
    A->>P: ¿Rol con permiso de escritura? ¿Duplicado (mismo SHA-256)?
    A->>S: Sube <org_id>/<uuid>.<ext> (sin sobrescribir)
    A->>P: documents + invoices (pendiente) + processing_jobs (en cola) + auditoría
    A-->>B: 201 + aviso de duplicado si procede
    B->>B: router.refresh() → el historial se vuelve a pintar en el servidor
```

Para abrir un archivo, el enlace del historial apunta a `/api/documentos/<id>/archivo`. Ese route handler pide al API una **URL firmada de 120 s** en el momento del clic y redirige a ella.

## Archivos principales

| Capa | Archivo | Qué hace |
|---|---|---|
| API | `app/domain/files.py` | Validación pura: firma, extensión, PDF dañado o cifrado, páginas, imágenes gigantes, limpieza del nombre |
| API | `app/storage/client.py` | Adaptador de la API REST de Supabase Storage (subir, firmar, listar, borrar) |
| API | `app/services/documents.py` | Casos de uso: subir, listar, firmar, eliminar |
| API | `app/api/routes/documents.py` | Endpoints y lectura del cuerpo con límite |
| Web | `src/app/api/documentos/route.ts` | Pasarela de subida (CSRF + streaming) |
| Web | `src/app/api/documentos/[id]/archivo/route.ts` | Redirección a la URL firmada |
| Web | `src/components/documents/uploader.tsx` | Zona de subida, cola con concurrencia 3, progreso y errores por archivo |
| Web | `src/components/documents/upload-history.tsx` | Historial paginado (componente de servidor) |

## Decisiones

| Decisión | Motivo |
|---|---|
| **El tipo se decide por el contenido**, no por la extensión ni por el `Content-Type` | Ambos los controla el cliente. Un `.pdf` que en realidad es una imagen se rechaza en lugar de adivinar. |
| **Validación doble**: navegador y API | La del navegador solo evita esperas inútiles. La que protege es la del API, que no se puede saltar. Un test E2E sube un PNG renombrado a `.pdf` para demostrar que el servidor lo detecta. |
| Se abre el PDF con PyMuPDF y la imagen con Pillow **antes de guardar** | Detecta archivos dañados, PDF con contraseña (el OCR no podría leerlos), PDF de más de 50 páginas e imágenes de más de 40 MP. La resolución se comprueba leyendo solo la cabecera, sin decodificar la imagen: así una «bomba de descompresión» no llega a cargarse en memoria. |
| PyMuPDF y Pillow se ejecutan con `asyncio.to_thread` | Son código síncrono que usa CPU; en el bucle de eventos bloquearían al resto de peticiones. |
| El cuerpo de la petición es el **archivo en binario**, no `multipart/form-data` | Permite leerlo en streaming y cortar al superar el límite aunque `Content-Length` mienta. Además evita una dependencia (`python-multipart`). |
| La subida pasa por un **route handler** de Next y no por una Server Action | Las Server Actions cargan el archivo entero en memoria (límite de 1 MB por defecto) y no informan del progreso. |
| `/api/*` queda **fuera del proxy** de Next | El proxy almacena en memoria hasta 10 MB del cuerpo para poder leerlo dos veces y truncaría un PDF de 15 MB. La sesión la comprueban `apiFetch` y el API. |
| **XMLHttpRequest** en lugar de `fetch` en el navegador | Es la única API que da el progreso de subida (`xhr.upload.onprogress`). |
| Protección **CSRF**: se comprueba `Origin` y se exige la cabecera `X-Filename` | Una web ajena no puede enviar esa cabecera sin una petición previa de CORS, que no se autoriza. |
| Rutas de Storage `<organization_id>/<uuid>.<ext>` | Ningún texto del usuario llega a la ruta: no hay *path traversal*. La primera carpeta es la organización, la que comprueba la política RLS de `storage.objects`. |
| Bucket **privado** y **URLs firmadas de 120 s** generadas al hacer clic | El HTML nunca contiene una URL de descarga válida. Los enlaces del historial no caducan porque cada clic genera una nueva. |
| La clave secreta de Supabase **solo vive en el API** | Con ella se puede todo en Storage; el navegador y Next.js nunca la tienen. |
| Duplicados: **se aceptan y se avisa** | Subir dos veces el mismo archivo suele ser un error, pero no siempre (p. ej. otra cuenta, o un documento borrado y vuelto a subir). Se compara el SHA-256 y el usuario decide. |
| Orden con Storage: **subir antes de insertar** y **borrar después de eliminar la fila** | Si algo falla a mitad, lo peor que queda es un archivo sin referencia (inaccesible), nunca una fila que apunta a un archivo inexistente. Al subir, si falla la base de datos, se borra el archivo (compensación). |
| Al subir se crean la **factura** (estado «pendiente de procesamiento») y el **trabajo en cola** | El worker de la Fase 5 solo tendrá que consumir la cola. La interfaz indica honestamente «En cola» y que la lectura automática está en desarrollo. |
| Una factura **confirmada** no se puede borrar eliminando su documento (409) | Se protege el dato ya validado por una persona. |
| Al eliminar la cuenta se borra la carpeta de cada organización eliminada | La función SQL ya devolvía esas organizaciones; ahora la API vacía sus carpetas en Storage. |
| `getMe` memorizado con `cache()` de React | El layout, la zona de subida y el historial comparten una sola llamada a `/v1/me` por petición. |

## Problemas encontrados

| Problema | Causa | Solución |
|---|---|---|
| Volver a elegir el mismo archivo no hacía nada | El navegador no dispara `change` si el `<input type=file>` ya contiene ese archivo | Vaciar `input.value` tras cada selección. Lo detectó el test E2E de duplicados. |
| En móvil, el historial ensanchaba toda la página | Los elementos de un grid CSS no encogen por debajo de su contenido (`min-width: auto`) | `grid-cols-1` (`minmax(0, 1fr)`) y, en móvil, fecha y estado bajo el nombre |
| Tests E2E con avisos duplicados e indicador «Rendering...» | Playwright reutilizaba un `next dev` ya abierto en el puerto 3000 (en desarrollo React ejecuta los efectos dos veces) | Los E2E se pueden ejecutar en otro puerto (`E2E_PORT`). El helper de Mailpit devuelve solo la ruta del enlace para que funcione en cualquier puerto. |
| Alta lenta con 7 tests en paralelo | *Hash* de la contraseña + envío del correo | Espera de 15 s solo en ese paso del test |

## Preguntas típicas de entrevista

- **¿Por qué no basta con validar en el frontend?** Porque cualquiera puede llamar al API directamente. El frontend valida para la experiencia de usuario; el backend, para la seguridad.
- **¿Cómo detectas el tipo real de un archivo?** Por sus primeros bytes (*magic bytes*): `%PDF-`, `FF D8 FF` (JPEG) y `89 50 4E 47 0D 0A 1A 0A` (PNG). Después lo abro con un lector específico para comprobar que no está dañado.
- **¿Qué es una URL firmada?** Una URL con un token que autoriza un único objeto durante un tiempo limitado. Permite servir archivos privados sin hacer público el bucket ni dar credenciales al navegador.
- **¿Qué pasa si falla Storage a mitad de una operación?** Ver «Orden con Storage»: el diseño elige el fallo menos dañino y lo registra.
- **¿Cómo evitas que un archivo de 1 GB tumbe el servidor?** Se compara `Content-Length` con el límite antes de leer y se cuentan los bytes recibidos mientras se leen. El proxy de Next se salta para no almacenar el cuerpo en memoria, y la pasarela lo reenvía en streaming.
