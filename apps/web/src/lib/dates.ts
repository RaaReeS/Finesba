/** Fecha de hoy en España como "AAAA-MM-DD" (el servidor puede estar en UTC). */
export function todayInSpain(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(now);
}
