import "server-only";

import { z } from "zod";

import { apiFetch } from "@/lib/api/client";

// Importes y tipos llegan como texto decimal ("1234.56"): nunca se convierten a number.
const decimal = z
  .string()
  .regex(/^-?\d+\.\d{2}$/)
  .nullable();

export const invoiceStatusSchema = z.enum([
  "pending_processing",
  "processing",
  "failed",
  "needs_review",
  "validated",
]);
export type InvoiceStatus = z.infer<typeof invoiceStatusSchema>;

export const taxKinds = ["iva", "igic", "ipsi", "recargo_equivalencia", "irpf"] as const;

const taxLineSchema = z.object({
  kind: z.enum(taxKinds),
  rate: decimal,
  base: decimal,
  amount: decimal,
});

const alertSchema = z.object({
  code: z.string(),
  severity: z.enum(["info", "warning", "error"]),
  message: z.string(),
  field: z.string().nullable(),
  details: z.record(z.string(), z.unknown()),
});

export type InvoiceAlert = z.infer<typeof alertSchema>;

const fieldsSchema = z.object({
  invoice_number: z.string().nullable(),
  issue_date: z.iso.date().nullable(),
  due_date: z.iso.date().nullable(),
  supplier_name: z.string().nullable(),
  supplier_tax_id: z.string().nullable(),
  supplier_iban: z.string().nullable(),
  customer_name: z.string().nullable(),
  customer_tax_id: z.string().nullable(),
  currency: z.string(),
  subtotal: decimal,
  tax_total: decimal,
  withholding_total: decimal,
  total: decimal,
  category_id: z.uuid().nullable(),
  taxes: z.array(taxLineSchema),
});

export type InvoiceFields = z.infer<typeof fieldsSchema>;

export const invoiceDetailSchema = z.object({
  id: z.uuid(),
  status: invoiceStatusSchema,
  updated_at: z.string(),
  validated_at: z.string().nullable(),
  supplier_id: z.uuid().nullable(),
  document: z
    .object({
      id: z.uuid(),
      original_filename: z.string(),
      mime_type: z.string(),
      page_count: z.number().int().min(1),
    })
    .nullable(),
  fields: fieldsSchema,
  extraction: z
    .object({
      provider: z.string(),
      model: z.string().nullable(),
      requested_provider: z.string().nullable().default(null),
      fallback_reason: z.string().nullable().default(null),
      text_source: z.enum(["pdf_text", "ocr", "mixed"]),
      created_at: z.string(),
      values: z.record(z.string(), z.unknown()),
      evidence: z.record(z.string(), z.object({ page: z.number().int(), text: z.string() })),
    })
    .nullable(),
  alerts: z.array(alertSchema),
  meta: z.object({
    tags: z.array(z.string()),
    notes: z.string().nullable(),
    payment_status: z.enum(["pending", "paid"]),
    effective_payment_status: z.enum(["pending", "paid", "overdue"]),
    paid_at: z.iso.date().nullable(),
  }),
  can_edit: z.boolean(),
  can_write: z.boolean(),
  processing_error: z.string().nullable(),
});

export type InvoiceDetail = z.infer<typeof invoiceDetailSchema>;

export const categorySchema = z.object({
  id: z.uuid(),
  name: z.string(),
  color: z.string().nullable(),
  is_system: z.boolean(),
  invoice_count: z.number().int(),
  supplier_count: z.number().int(),
});

export type Category = z.infer<typeof categorySchema>;

export const categoryRefSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  color: z.string().nullable(),
});

const listItemSchema = z.object({
  id: z.uuid(),
  status: invoiceStatusSchema,
  payment_status: z.enum(["pending", "paid", "overdue"]),
  paid_at: z.iso.date().nullable(),
  invoice_number: z.string().nullable(),
  issue_date: z.iso.date().nullable(),
  due_date: z.iso.date().nullable(),
  supplier_id: z.uuid().nullable(),
  supplier_name: z.string().nullable(),
  category: categoryRefSchema.nullable(),
  total: decimal,
  currency: z.string(),
  tags: z.array(z.string()),
  open_alerts: z.number().int(),
  document_id: z.uuid().nullable(),
  document_filename: z.string().nullable(),
  created_at: z.string(),
});

export type InvoiceListItem = z.infer<typeof listItemSchema>;

const invoicePageSchema = z.object({
  items: z.array(listItemSchema),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
});

export type InvoicePage = z.infer<typeof invoicePageSchema>;

const historySchema = z.array(
  z.object({
    action: z.string(),
    label: z.string(),
    actor: z.enum(["you", "member", "system"]),
    created_at: z.string(),
    details: z.array(z.string()),
  }),
);

export type InvoiceHistory = z.infer<typeof historySchema>;

const countsSchema = z.object({
  pending_processing: z.number().int(),
  processing: z.number().int(),
  failed: z.number().int(),
  needs_review: z.number().int(),
  validated: z.number().int(),
  next_review_id: z.uuid().nullable(),
});

export type InvoiceCounts = z.infer<typeof countsSchema>;

/** Lo que envía el formulario: los importes como los escribe la persona ("1.234,56"). */
export type InvoiceDraft = {
  invoice_number: string;
  issue_date: string;
  due_date: string;
  supplier_name: string;
  supplier_tax_id: string;
  supplier_iban: string;
  customer_name: string;
  customer_tax_id: string;
  currency: string;
  subtotal: string;
  tax_total: string;
  withholding_total: string;
  total: string;
  category_id: string;
  taxes: { kind: (typeof taxKinds)[number]; rate: string; base: string; amount: string }[];
};

function body(draft: InvoiceDraft, updatedAt: string, extra: Record<string, unknown> = {}) {
  const empty = (v: string) => (v.trim() === "" ? null : v);
  return JSON.stringify({
    ...Object.fromEntries(
      Object.entries(draft).map(([k, v]) => [k, typeof v === "string" ? empty(v) : v]),
    ),
    currency: draft.currency.trim() || "EUR",
    taxes: draft.taxes.map((t) => ({
      kind: t.kind,
      rate: empty(t.rate),
      base: empty(t.base),
      amount: empty(t.amount),
    })),
    expected_updated_at: updatedAt,
    ...extra,
  });
}

export async function getInvoice(id: string): Promise<InvoiceDetail> {
  const res = await apiFetch(`/v1/invoices/${id}`);
  return invoiceDetailSchema.parse(await res.json());
}

export async function listCategories(): Promise<Category[]> {
  const res = await apiFetch("/v1/categories");
  return z.array(categorySchema).parse(await res.json());
}

export async function getInvoiceCounts(): Promise<InvoiceCounts> {
  const res = await apiFetch("/v1/invoices/counts");
  return countsSchema.parse(await res.json());
}

export async function checkInvoice(id: string, draft: InvoiceDraft, updatedAt: string) {
  const res = await apiFetch(`/v1/invoices/${id}/check`, {
    method: "POST",
    body: body(draft, updatedAt),
  });
  return z.object({ alerts: z.array(alertSchema) }).parse(await res.json()).alerts;
}

export async function saveInvoice(id: string, draft: InvoiceDraft, updatedAt: string) {
  const res = await apiFetch(`/v1/invoices/${id}`, { method: "PUT", body: body(draft, updatedAt) });
  return invoiceDetailSchema.parse(await res.json());
}

export async function validateInvoice(
  id: string,
  draft: InvoiceDraft,
  updatedAt: string,
  acknowledgeWarnings: boolean,
) {
  const res = await apiFetch(`/v1/invoices/${id}/validate`, {
    method: "POST",
    body: body(draft, updatedAt, { acknowledge_warnings: acknowledgeWarnings }),
  });
  return invoiceDetailSchema.parse(await res.json());
}

export async function reopenInvoice(id: string, updatedAt: string) {
  const res = await apiFetch(`/v1/invoices/${id}/reopen`, {
    method: "POST",
    body: JSON.stringify({ expected_updated_at: updatedAt }),
  });
  return invoiceDetailSchema.parse(await res.json());
}

/** Filtros del listado, tal como van en la URL de /facturas. */
export type InvoiceQuery = {
  q?: string;
  status?: InvoiceStatus[];
  payment?: "pending" | "paid" | "overdue";
  category?: string;
  supplier_id?: string;
  tag?: string;
  date_from?: string;
  date_to?: string;
  min_total?: string;
  max_total?: string;
  sort?: "issue_date" | "due_date" | "total" | "supplier" | "created";
  order?: "asc" | "desc";
  limit?: number;
  offset?: number;
};

export async function listInvoices(query: InvoiceQuery): Promise<InvoicePage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === "") continue;
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v));
    else params.set(key, String(value));
  }
  const res = await apiFetch(`/v1/invoices?${params}`);
  return invoicePageSchema.parse(await res.json());
}

export async function listTags() {
  const res = await apiFetch("/v1/invoices/tags");
  return z.array(z.object({ tag: z.string(), count: z.number().int() })).parse(await res.json());
}

export async function getInvoiceHistory(id: string): Promise<InvoiceHistory> {
  const res = await apiFetch(`/v1/invoices/${id}/history`);
  return historySchema.parse(await res.json());
}

export type InvoiceDetailsPatch = {
  tags?: string[];
  notes?: string | null;
  payment_status?: "pending" | "paid";
  paid_at?: string | null;
  category_id?: string | null;
};

export async function updateInvoiceDetails(
  id: string,
  patch: InvoiceDetailsPatch,
  updatedAt: string,
): Promise<InvoiceDetail> {
  const res = await apiFetch(`/v1/invoices/${id}/details`, {
    method: "PATCH",
    body: JSON.stringify({ ...patch, expected_updated_at: updatedAt }),
  });
  return invoiceDetailSchema.parse(await res.json());
}

export type BulkAction = "set_category" | "add_tag" | "remove_tag" | "mark_paid" | "mark_pending";

export async function bulkUpdateInvoices(body: {
  ids: string[];
  action: BulkAction;
  category_id?: string | null;
  tag?: string;
  paid_at?: string;
}) {
  const res = await apiFetch("/v1/invoices/bulk", { method: "POST", body: JSON.stringify(body) });
  return z.object({ updated: z.number().int(), skipped: z.number().int() }).parse(await res.json());
}
