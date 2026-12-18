/**
 * Parámetros de la exportación: de la URL en español (formulario de /exportar y
 * enlaces de la tabla de facturas) a los del API. Compartido por servidor y cliente.
 */
import { z } from "zod";

export const EXPORT_FORMATS = [
  {
    value: "excel",
    api: "xlsx",
    label: "Excel",
    description: "Hojas de facturas, de impuestos (una fila por línea) y de información.",
  },
  {
    value: "csv",
    api: "csv",
    label: "CSV",
    description: "Separado por «;», con coma decimal: se abre bien en Excel en español.",
  },
  {
    value: "pdf",
    api: "pdf",
    label: "Informe PDF",
    description: "Resumen con totales por categoría y proveedor, y el detalle de cada factura.",
  },
  {
    value: "json",
    api: "json",
    label: "JSON",
    description: "Para otros programas: fechas ISO e importes como texto con punto decimal.",
  },
] as const;

export type ExportFormatValue = (typeof EXPORT_FORMATS)[number]["value"];

/** Máximo de facturas por exportación (el API devuelve 422 si se supera). */
export const MAX_EXPORT_ROWS = 5000;

const isoDate = z.iso.date();
const uuid = z.uuid();

export type ExportState = {
  formato: ExportFormatValue;
  desde: string;
  hasta: string;
  proveedores: string[];
  categorias: string[]; // UUID o «ninguna»
  todas: boolean; // false = solo confirmadas
  ids: string[];
};

type Params = Record<string, string | string[] | undefined> | URLSearchParams;

function all(params: Params, key: string): string[] {
  if (params instanceof URLSearchParams) return params.getAll(key);
  const value = params[key];
  return value === undefined ? [] : Array.isArray(value) ? value : [value];
}

export function parseExportState(params: Params): ExportState {
  const first = (key: string) => all(params, key)[0] ?? "";
  const formato = EXPORT_FORMATS.find((f) => f.value === first("formato"))?.value ?? "excel";
  const date = (key: string) => (isoDate.safeParse(first(key)).success ? first(key) : "");
  return {
    formato,
    desde: date("desde"),
    hasta: date("hasta"),
    proveedores: all(params, "proveedor").filter((v) => uuid.safeParse(v).success),
    categorias: all(params, "categoria").filter(
      (v) => v === "ninguna" || uuid.safeParse(v).success,
    ),
    todas: first("estado") === "todas",
    ids: all(params, "id").filter((v) => uuid.safeParse(v).success),
  };
}

/** Consulta para `GET /v1/exports/invoices`. */
export function exportApiQuery(state: ExportState): URLSearchParams {
  const query = new URLSearchParams();
  query.set("format", EXPORT_FORMATS.find((f) => f.value === state.formato)!.api);
  if (state.desde) query.set("date_from", state.desde);
  if (state.hasta) query.set("date_to", state.hasta);
  for (const id of state.proveedores) query.append("supplier_id", id);
  for (const c of state.categorias) query.append("category", c === "ninguna" ? "none" : c);
  if (state.ids.length) {
    // Una selección exporta exactamente lo elegido, sea cual sea su estado.
    for (const id of state.ids) query.append("id", id);
  } else if (!state.todas) {
    query.set("status", "validated");
  }
  return query;
}

/** Enlace de descarga de una selección de la tabla de facturas. */
export function selectionExportHref(formato: ExportFormatValue, ids: string[]): string {
  const params = new URLSearchParams({ formato });
  for (const id of ids) params.append("id", id);
  return `/api/exportar?${params}`;
}

/** Vuelta al formulario (con lo elegido) cuando el API rechaza la exportación. */
export function exportFormHref(state: ExportState, error: string): string {
  const params = new URLSearchParams({ formato: state.formato, error });
  if (state.desde) params.set("desde", state.desde);
  if (state.hasta) params.set("hasta", state.hasta);
  for (const id of state.proveedores) params.append("proveedor", id);
  for (const c of state.categorias) params.append("categoria", c);
  if (state.todas) params.set("estado", "todas");
  return `/exportar?${params}`;
}
