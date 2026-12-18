import "server-only";

import { z } from "zod";

import { apiFetch } from "@/lib/api/client";

// Importes y tipos llegan como texto decimal ("1234.56"): nunca se convierten a number.
const decimal = z
  .string()
  .regex(/^-?\d+\.\d{2}$/)
  .nullable();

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
  status: z.enum(["pending_processing", "processing", "failed", "needs_review", "validated"]),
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
      text_source: z.enum(["pdf_text", "ocr", "mixed"]),
      created_at: z.string(),
      values: z.record(z.string(), z.unknown()),
      evidence: z.record(z.string(), z.object({ page: z.number().int(), text: z.string() })),
    })
    .nullable(),
  alerts: z.array(alertSchema),
  can_edit: z.boolean(),
  can_write: z.boolean(),
  processing_error: z.string().nullable(),
});

export type InvoiceDetail = z.infer<typeof invoiceDetailSchema>;

const categorySchema = z.object({
  id: z.uuid(),
  name: z.string(),
  color: z.string().nullable(),
  is_system: z.boolean(),
});

export type Category = z.infer<typeof categorySchema>;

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
