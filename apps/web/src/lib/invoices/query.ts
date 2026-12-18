import type { InvoiceQuery, InvoiceStatus } from "@/lib/api/invoices";

/**
 * Filtros del listado de facturas ↔ parámetros de la URL (/facturas?…).
 *
 * La URL es la fuente de verdad: se puede compartir, recargar o volver atrás y
 * se ve lo mismo. Los nombres van en español; los valores se validan aquí y lo
 * que no se reconoce se ignora (el API vuelve a validar todo).
 */

export const PAGE_SIZE = 25;

export const STATUS_OPTIONS: { value: InvoiceStatus; label: string }[] = [
  { value: "needs_review", label: "Pendientes de revisión" },
  { value: "validated", label: "Confirmadas" },
  { value: "failed", label: "No se pudieron leer" },
  { value: "pending_processing", label: "En cola" },
  { value: "processing", label: "Procesando" },
];

export const PAYMENT_OPTIONS = [
  { value: "pending", label: "Pendientes de pago" },
  { value: "overdue", label: "Vencidas" },
  { value: "paid", label: "Pagadas" },
] as const;

export const SORT_OPTIONS = [
  { value: "subida-desc", label: "Subidas recientemente", sort: "created", order: "desc" },
  { value: "fecha-desc", label: "Fecha de emisión (reciente)", sort: "issue_date", order: "desc" },
  { value: "fecha-asc", label: "Fecha de emisión (antigua)", sort: "issue_date", order: "asc" },
  { value: "vencimiento-asc", label: "Vencimiento (próximo)", sort: "due_date", order: "asc" },
  { value: "total-desc", label: "Total (mayor)", sort: "total", order: "desc" },
  { value: "total-asc", label: "Total (menor)", sort: "total", order: "asc" },
  { value: "proveedor-asc", label: "Proveedor (A-Z)", sort: "supplier", order: "asc" },
] as const;

export type SortValue = (typeof SORT_OPTIONS)[number]["value"];

/** Parámetros de la URL ya interpretados (lo que entiende la interfaz). */
export type ListState = {
  q: string;
  estado: InvoiceStatus | "";
  pago: "pending" | "overdue" | "paid" | "";
  categoria: string; // id, "ninguna" o ""
  proveedor: string;
  etiqueta: string;
  desde: string;
  hasta: string;
  min: string;
  max: string;
  orden: SortValue;
  pagina: number;
};

export const EMPTY_STATE: ListState = {
  q: "",
  estado: "",
  pago: "",
  categoria: "",
  proveedor: "",
  etiqueta: "",
  desde: "",
  hasta: "",
  min: "",
  max: "",
  orden: "subida-desc",
  pagina: 1,
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

type RawParams = Record<string, string | string[] | undefined>;

function first(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
}

export function parseListState(raw: RawParams): ListState {
  const estado = first(raw.estado);
  const pago = first(raw.pago);
  const categoria = first(raw.categoria);
  const orden = first(raw.orden);
  const pagina = Number.parseInt(first(raw.pagina), 10);
  const amount = (v: string) => (/^-?[\d.,]{1,20}$/.test(v) ? v : "");
  return {
    q: first(raw.q).slice(0, 100),
    estado: STATUS_OPTIONS.some((o) => o.value === estado) ? (estado as InvoiceStatus) : "",
    pago: PAYMENT_OPTIONS.some((o) => o.value === pago) ? (pago as ListState["pago"]) : "",
    categoria: categoria === "ninguna" || UUID.test(categoria) ? categoria : "",
    proveedor: UUID.test(first(raw.proveedor)) ? first(raw.proveedor) : "",
    etiqueta: first(raw.etiqueta).slice(0, 30),
    desde: ISO_DATE.test(first(raw.desde)) ? first(raw.desde) : "",
    hasta: ISO_DATE.test(first(raw.hasta)) ? first(raw.hasta) : "",
    min: amount(first(raw.min)),
    max: amount(first(raw.max)),
    orden: SORT_OPTIONS.some((o) => o.value === orden) ? (orden as SortValue) : "subida-desc",
    pagina: Number.isFinite(pagina) && pagina > 0 && pagina <= 4000 ? pagina : 1,
  };
}

/** Estado → consulta del API. */
export function toApiQuery(state: ListState): InvoiceQuery {
  const sort = SORT_OPTIONS.find((o) => o.value === state.orden) ?? SORT_OPTIONS[0];
  return {
    q: state.q || undefined,
    status: state.estado ? [state.estado] : undefined,
    payment: state.pago || undefined,
    category: state.categoria === "ninguna" ? "none" : state.categoria || undefined,
    supplier_id: state.proveedor || undefined,
    tag: state.etiqueta || undefined,
    date_from: state.desde || undefined,
    date_to: state.hasta || undefined,
    min_total: state.min || undefined,
    max_total: state.max || undefined,
    sort: sort.sort,
    order: sort.order,
    limit: PAGE_SIZE,
    offset: (state.pagina - 1) * PAGE_SIZE,
  };
}

/** Estado → URL. Los valores por defecto no se escriben para que quede limpia. */
export function listHref(state: ListState, changes: Partial<ListState> = {}): string {
  const next = { ...state, ...changes };
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(next)) {
    if (value === "" || value === EMPTY_STATE[key as keyof ListState]) continue;
    params.set(key, String(value));
  }
  const query = params.toString();
  return query ? `/facturas?${query}` : "/facturas";
}

/** Filtros activos (para «Limpiar filtros» y el aviso de «sin resultados»). */
export function activeFilterCount(state: ListState): number {
  const keys: (keyof ListState)[] = [
    "q",
    "estado",
    "pago",
    "categoria",
    "proveedor",
    "etiqueta",
    "desde",
    "hasta",
    "min",
    "max",
  ];
  return keys.filter((k) => state[k] !== "").length;
}
