import type { InvoiceStatus } from "@/lib/api/invoices";

/**
 * Filtros del dashboard ↔ URL (/panel?periodo=…&proveedor=…). Igual que en el
 * listado de facturas: la URL es la fuente de verdad y lo desconocido se ignora.
 */

export const PERIOD_OPTIONS = [
  { value: "12m", label: "Últimos 12 meses" },
  { value: "mes", label: "Este mes" },
  { value: "mes-anterior", label: "Mes anterior" },
  { value: "3m", label: "Últimos 3 meses" },
  { value: "anio", label: "Este año" },
  { value: "anio-anterior", label: "Año anterior" },
  { value: "personalizado", label: "Personalizado" },
] as const;

export type PeriodValue = (typeof PERIOD_OPTIONS)[number]["value"];

export const DASHBOARD_STATUS_OPTIONS: { value: InvoiceStatus; label: string }[] = [
  { value: "validated", label: "Confirmadas" },
  { value: "needs_review", label: "Pendientes de revisión" },
  { value: "failed", label: "No se pudieron leer" },
];

export type DashboardState = {
  periodo: PeriodValue;
  desde: string;
  hasta: string;
  proveedor: string;
  categoria: string; // id, "ninguna" o ""
  estado: InvoiceStatus | "";
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
}

export function parseDashboardState(raw: Record<string, string | string[] | undefined>) {
  const periodo = first(raw.periodo);
  const categoria = first(raw.categoria);
  const estado = first(raw.estado);
  const desde = ISO_DATE.test(first(raw.desde)) ? first(raw.desde) : "";
  const hasta = ISO_DATE.test(first(raw.hasta)) ? first(raw.hasta) : "";
  const known = PERIOD_OPTIONS.some((o) => o.value === periodo);
  return {
    // Con fechas sueltas en la URL y sin periodo, se entiende «personalizado».
    periodo: known ? (periodo as PeriodValue) : desde || hasta ? "personalizado" : "12m",
    desde,
    hasta,
    proveedor: UUID.test(first(raw.proveedor)) ? first(raw.proveedor) : "",
    categoria: categoria === "ninguna" || UUID.test(categoria) ? categoria : "",
    estado: DASHBOARD_STATUS_OPTIONS.some((o) => o.value === estado)
      ? (estado as InvoiceStatus)
      : "",
  } satisfies DashboardState;
}

function iso(d: Date): string {
  return d.toISOString().slice(0, 10);
}

/** Primer y último día del periodo elegido (en fechas de calendario, UTC puro). */
export function periodRange(state: DashboardState, today: string): { from?: string; to?: string } {
  const [y, m] = today.split("-").map(Number) as [number, number];
  const monthStart = (year: number, month: number) => new Date(Date.UTC(year, month - 1, 1));
  const monthEnd = (year: number, month: number) => new Date(Date.UTC(year, month, 0));
  switch (state.periodo) {
    case "mes":
      return { from: iso(monthStart(y, m)), to: iso(monthEnd(y, m)) };
    case "mes-anterior":
      return { from: iso(monthStart(y, m - 1)), to: iso(monthEnd(y, m - 1)) };
    case "3m":
      return { from: iso(monthStart(y, m - 2)), to: iso(monthEnd(y, m)) };
    case "anio":
      return { from: `${y}-01-01`, to: `${y}-12-31` };
    case "anio-anterior":
      return { from: `${y - 1}-01-01`, to: `${y - 1}-12-31` };
    case "personalizado":
      return { from: state.desde || undefined, to: state.hasta || undefined };
    default:
      return {}; // el API aplica los últimos 12 meses
  }
}

export function dashboardHref(state: DashboardState, changes: Partial<DashboardState> = {}) {
  const next = { ...state, ...changes };
  const params = new URLSearchParams();
  if (next.periodo !== "12m") params.set("periodo", next.periodo);
  if (next.periodo === "personalizado") {
    if (next.desde) params.set("desde", next.desde);
    if (next.hasta) params.set("hasta", next.hasta);
  }
  if (next.proveedor) params.set("proveedor", next.proveedor);
  if (next.categoria) params.set("categoria", next.categoria);
  if (next.estado) params.set("estado", next.estado);
  const query = params.toString();
  return query ? `/panel?${query}` : "/panel";
}

export function hasDashboardFilters(state: DashboardState): boolean {
  return state.periodo !== "12m" || !!state.proveedor || !!state.categoria || !!state.estado;
}

/** "2026-11" → "nov 2026" / "noviembre de 2026". */
export function monthLabel(key: string, style: "short" | "long" = "short"): string {
  const [y, m] = key.split("-").map(Number) as [number, number];
  const date = new Date(Date.UTC(y, m - 1, 1));
  return new Intl.DateTimeFormat("es-ES", {
    month: style,
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}
