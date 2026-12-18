/** Orden y URL del listado de proveedores (compartido por servidor y cliente). */

export const SUPPLIER_SORTS = [
  { value: "nombre", label: "Nombre (A-Z)", sort: "name", order: "asc" },
  { value: "gasto", label: "Mayor gasto confirmado", sort: "spend", order: "desc" },
  { value: "facturas", label: "Más facturas", sort: "invoices", order: "desc" },
  { value: "reciente", label: "Factura más reciente", sort: "last_invoice", order: "desc" },
] as const;

export type SupplierSortValue = (typeof SUPPLIER_SORTS)[number]["value"];

export function supplierHref(q: string, orden: SupplierSortValue, pagina = 1) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (orden !== "nombre") params.set("orden", orden);
  if (pagina > 1) params.set("pagina", String(pagina));
  const query = params.toString();
  return query ? `/proveedores?${query}` : "/proveedores";
}
