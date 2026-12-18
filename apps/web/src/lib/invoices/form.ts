import type { InvoiceDetail, InvoiceDraft } from "@/lib/api/invoices";

/**
 * Utilidades del formulario de revisión (cliente y servidor).
 *
 * Los importes se manejan siempre como texto: la web solo cambia el separador
 * decimal para mostrarlos ("1234.56" → "1234,56"). La conversión real a número
 * la hace el API con Decimal; aquí no se hacen cálculos.
 */

export const SCALAR_FIELDS = [
  "invoice_number",
  "issue_date",
  "due_date",
  "supplier_name",
  "supplier_tax_id",
  "supplier_iban",
  "customer_name",
  "customer_tax_id",
  "currency",
  "subtotal",
  "tax_total",
  "withholding_total",
  "total",
] as const;

export type ScalarField = (typeof SCALAR_FIELDS)[number];

export const AMOUNT_FIELDS = new Set<string>([
  "subtotal",
  "tax_total",
  "withholding_total",
  "total",
]);

export const FIELD_LABELS: Record<ScalarField | "category_id", string> = {
  invoice_number: "Número de factura",
  issue_date: "Fecha de emisión",
  due_date: "Vencimiento",
  supplier_name: "Nombre o razón social",
  supplier_tax_id: "NIF/CIF",
  supplier_iban: "IBAN",
  customer_name: "Nombre o razón social",
  customer_tax_id: "NIF/CIF",
  currency: "Moneda",
  subtotal: "Base imponible",
  tax_total: "Impuestos (IVA, IGIC…)",
  withholding_total: "Retención (IRPF)",
  total: "Total",
  category_id: "Categoría",
};

export const TAX_KIND_LABELS: Record<InvoiceDraft["taxes"][number]["kind"], string> = {
  iva: "IVA",
  igic: "IGIC",
  ipsi: "IPSI",
  recargo_equivalencia: "Recargo de equivalencia",
  irpf: "Retención IRPF",
};

/** "1234.56" → "1234,56" (sin separador de miles: más cómodo de editar). */
export function toInput(value: string | null): string {
  return value === null ? "" : value.replace(".", ",");
}

export function draftFromDetail(detail: InvoiceDetail): InvoiceDraft {
  const f = detail.fields;
  return {
    invoice_number: f.invoice_number ?? "",
    issue_date: f.issue_date ?? "",
    due_date: f.due_date ?? "",
    supplier_name: f.supplier_name ?? "",
    supplier_tax_id: f.supplier_tax_id ?? "",
    supplier_iban: f.supplier_iban ?? "",
    customer_name: f.customer_name ?? "",
    customer_tax_id: f.customer_tax_id ?? "",
    currency: f.currency,
    subtotal: toInput(f.subtotal),
    tax_total: toInput(f.tax_total),
    withholding_total: toInput(f.withholding_total),
    total: toInput(f.total),
    category_id: f.category_id ?? "",
    taxes: f.taxes.map((t) => ({
      kind: t.kind,
      rate: toInput(t.rate),
      base: toInput(t.base),
      amount: toInput(t.amount),
    })),
  };
}

/**
 * Forma canónica de un importe escrito, solo para comparar con lo leído (no
 * para calcular). Devuelve null si no se reconoce: se considera distinto.
 */
export function canonicalAmount(raw: string): string | null {
  let text = raw.replace(/[\s€]/g, "").replace(/EUR/i, "");
  if (text === "") return null;
  if (text.includes(",")) text = text.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d{1,3}(\.\d{3})+$/.test(text)) text = text.replace(/\./g, "");
  const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(text);
  if (!match) return null;
  const integer = (match[2] ?? "").replace(/^0+(?=\d)/, "");
  return `${match[1]}${integer}.${(match[3] ?? "").padEnd(2, "0")}`;
}

function canonicalText(raw: string) {
  return raw.trim().replace(/\s+/g, " ").toLocaleLowerCase("es");
}

/** ¿El valor actual del campo es el que leyó el extractor? */
export function sameAsExtracted(field: string, current: string, extracted: unknown): boolean {
  if (extracted === null || extracted === undefined) return current.trim() === "";
  const value = String(extracted);
  if (AMOUNT_FIELDS.has(field)) return canonicalAmount(current) === value;
  if (field === "supplier_tax_id" || field === "customer_tax_id" || field === "supplier_iban") {
    return current.replace(/[^0-9a-z]/gi, "").toUpperCase() === value.toUpperCase();
  }
  return canonicalText(current) === canonicalText(value);
}

/** Formato de moneda a partir del texto decimal (sin pasar por coma flotante). */
export function formatMoney(value: string, currency: string) {
  try {
    return new Intl.NumberFormat("es-ES", { style: "currency", currency }).format(
      value as Intl.StringNumericLiteral,
    );
  } catch {
    return `${value} ${currency}`;
  }
}
