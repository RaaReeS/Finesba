/** Formatos de presentación en español (solo mostrar: no se calcula nada aquí). */

const dateFormat = new Intl.DateTimeFormat("es-ES", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  timeZone: "UTC", // las fechas de factura no tienen hora: evita saltos de día
});

/** "2026-11-03" → "03/11/2026". */
export function formatDate(iso: string | null): string {
  return iso ? dateFormat.format(new Date(`${iso}T00:00:00Z`)) : "—";
}

/** Importe a partir del texto decimal ("1234.56"), sin pasar por coma flotante. */
export function formatMoney(value: string | null, currency = "EUR"): string {
  if (value === null) return "—";
  try {
    return new Intl.NumberFormat("es-ES", { style: "currency", currency }).format(
      value as Intl.StringNumericLiteral,
    );
  } catch {
    return `${value} ${currency}`;
  }
}
