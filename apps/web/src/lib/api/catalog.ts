import "server-only";

import { z } from "zod";

import { apiFetch } from "@/lib/api/client";
import { type Category, categoryRefSchema, categorySchema } from "@/lib/api/invoices";

const decimal = z
  .string()
  .regex(/^-?\d+\.\d{2}$/)
  .nullable();

const statsSchema = z.object({
  invoice_count: z.number().int(),
  validated_count: z.number().int(),
  total_validated_eur: decimal,
  has_other_currencies: z.boolean(),
  last_issue_date: z.iso.date().nullable(),
});

const supplierItemSchema = statsSchema.extend({
  id: z.uuid(),
  name: z.string(),
  tax_id: z.string().nullable(),
  iban_last4: z.string().nullable(),
  default_category: categoryRefSchema.nullable(),
});

export type SupplierListItem = z.infer<typeof supplierItemSchema>;

const supplierPageSchema = z.object({
  items: z.array(supplierItemSchema),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
});

export type SupplierPage = z.infer<typeof supplierPageSchema>;

export const supplierDetailSchema = statsSchema.extend({
  id: z.uuid(),
  name: z.string(),
  tax_id: z.string().nullable(),
  iban: z.string().nullable(),
  email: z.string().nullable(),
  phone: z.string().nullable(),
  address: z.string().nullable(),
  notes: z.string().nullable(),
  default_category: categoryRefSchema.nullable(),
  created_at: z.string(),
  updated_at: z.string(),
  can_write: z.boolean(),
});

export type SupplierDetail = z.infer<typeof supplierDetailSchema>;

/** Lo que envía el formulario de proveedor (texto tal cual; el API normaliza). */
export type SupplierForm = {
  name: string;
  tax_id: string;
  iban: string;
  email: string;
  phone: string;
  address: string;
  notes: string;
  default_category_id: string;
};

export type SupplierQuery = {
  q?: string;
  sort?: "name" | "invoices" | "spend" | "last_invoice";
  order?: "asc" | "desc";
  limit?: number;
  offset?: number;
};

function supplierBody(form: SupplierForm) {
  const empty = (v: string) => (v.trim() === "" ? null : v);
  return {
    name: form.name,
    tax_id: empty(form.tax_id),
    iban: empty(form.iban),
    email: empty(form.email),
    phone: empty(form.phone),
    address: empty(form.address),
    notes: empty(form.notes),
    default_category_id: empty(form.default_category_id),
  };
}

export async function listSuppliers(query: SupplierQuery): Promise<SupplierPage> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  const res = await apiFetch(`/v1/suppliers?${params}`);
  return supplierPageSchema.parse(await res.json());
}

export async function getSupplier(id: string): Promise<SupplierDetail> {
  const res = await apiFetch(`/v1/suppliers/${id}`);
  return supplierDetailSchema.parse(await res.json());
}

export async function createSupplier(form: SupplierForm): Promise<SupplierDetail> {
  const res = await apiFetch("/v1/suppliers", {
    method: "POST",
    body: JSON.stringify(supplierBody(form)),
  });
  return supplierDetailSchema.parse(await res.json());
}

export async function updateSupplier(
  id: string,
  form: SupplierForm,
  updatedAt: string,
): Promise<SupplierDetail> {
  const res = await apiFetch(`/v1/suppliers/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ ...supplierBody(form), expected_updated_at: updatedAt }),
  });
  return supplierDetailSchema.parse(await res.json());
}

export async function deleteSupplier(id: string): Promise<void> {
  await apiFetch(`/v1/suppliers/${id}`, { method: "DELETE" });
}

export async function createCategory(name: string, color: string | null): Promise<Category> {
  const res = await apiFetch("/v1/categories", {
    method: "POST",
    body: JSON.stringify({ name, color }),
  });
  return categorySchema.parse(await res.json());
}

export async function updateCategory(
  id: string,
  patch: { name?: string; color?: string | null },
): Promise<Category> {
  const res = await apiFetch(`/v1/categories/${id}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  });
  return categorySchema.parse(await res.json());
}

export async function deleteCategory(id: string): Promise<void> {
  await apiFetch(`/v1/categories/${id}`, { method: "DELETE" });
}
