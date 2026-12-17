# Fase 3 · Interfaz principal y navegación: cómo funciona

## Estructura de rutas (App Router)

```
src/app/
├── (marketing)/          Layout con cabecera y pie públicos
│   ├── page.tsx          Landing (100 % estática: se sirve desde CDN sin tocar el servidor)
│   ├── privacidad/
│   └── estado/           Estado real de la API y la BD (dinámico, en streaming)
├── (auth)/               Tarjeta centrada: login, registro, recuperación
├── (app)/                Shell privado: sidebar + barra superior
│   ├── layout.tsx        Carga el usuario y el estado del sidebar (cookie)
│   ├── loading.tsx       Skeleton durante la navegación
│   ├── error.tsx         Error con botón de reintentar
│   ├── panel/ cuenta/
├── error.tsx             Error global
└── not-found.tsx         404 en español
```

Los paréntesis son *route groups*: agrupan rutas con un layout común sin aparecer en la URL.

## Decisiones

| Decisión | Motivo |
|---|---|
| El contenido de la landing vive en `components/marketing/content.ts`, con un campo `status` por función | Una sola fuente de verdad. La landing muestra «Disponible» o «En desarrollo» según el estado real y se actualiza al cerrar cada fase. |
| La ilustración del producto es HTML, no una captura, y lleva la etiqueta «Ilustración · datos ficticios» | Se adapta a modo claro/oscuro y a móvil, es accesible (`role="img"` + descripción) y no se presenta como uso real. Sus importes cuadran (120 + 21 % = 145,20). |
| Las secciones futuras aparecen en el menú deshabilitadas (`aria-disabled`) con «Pronto» | Comunican el alcance del producto sin enlaces a pantallas vacías o simuladas. Se activan cambiando `available` en `nav-config.ts`. |
| El sidebar recuerda si está plegado mediante una cookie que lee el servidor | Al recargar se pinta ya en su estado correcto, sin parpadeo. |
| `useIsMobile` reescrito con `useSyncExternalStore` | Es la API de React para suscribirse a estado externo (`matchMedia`); evita renders en cascada y cumple las reglas de lint de React 19. |
| El tema elegido con el botón de la barra se guarda en la cuenta y `ThemeSync` lo aplica al entrar | La preferencia se conserva entre navegadores y dispositivos. |
| Enlace «Saltar al contenido» y `id="contenido"` en el `<main>` de cada layout | Navegación por teclado y lectores de pantalla sin recorrer todo el menú. |

## Problemas encontrados

| Problema | Solución |
|---|---|
| La versión actual del sidebar de shadcn exige un `TooltipProvider` antepuesto | Añadido en `providers/theme-provider.tsx` para toda la aplicación |
| El test del atajo Ctrl+B fallaba de forma intermitente | El atajo se registra al hidratar; el test espera a que la página termine de cargar antes de pulsarlo |
