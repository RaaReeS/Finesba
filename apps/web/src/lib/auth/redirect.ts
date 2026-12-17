/**
 * Valida el destino tras iniciar sesión (`?next=`). Solo se aceptan rutas
 * internas: evita redirecciones abiertas hacia sitios externos
 * (p. ej. `//evil.com` o `https://evil.com`).
 */
export function safeNextPath(next: unknown, fallback = "/panel"): string {
  if (typeof next !== "string") return fallback;
  if (!next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  if (/[\r\n]/.test(next)) return fallback;
  return next;
}
