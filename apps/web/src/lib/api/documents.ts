import "server-only";

import { z } from "zod";

import { apiFetch } from "@/lib/api/client";

const statusSchema = z.enum([
  "pending_processing",
  "processing",
  "failed",
  "needs_review",
  "validated",
]);

// Datos leídos automáticamente (sin revisar). Los importes llegan como texto
// decimal ("121.00") para no perder precisión con números de coma flotante.
const summarySchema = z.object({
  supplier_name: z.string().nullable(),
  invoice_number: z.string().nullable(),
  issue_date: z.iso.date().nullable(),
  total: z
    .string()
    .regex(/^-?\d+\.\d{2}$/)
    .nullable(),
  currency: z.string(),
});

export type InvoiceSummary = z.infer<typeof summarySchema>;

export const documentSchema = z.object({
  id: z.uuid(),
  original_filename: z.string(),
  mime_type: z.string(),
  size_bytes: z.number().int(),
  page_count: z.number().int().nullable(),
  created_at: z.string(),
  invoice_id: z.uuid().nullable(),
  status: statusSchema.nullable(),
  summary: summarySchema.nullable().optional(),
  error_message: z.string().nullable().optional(),
});

export type DocumentItem = z.infer<typeof documentSchema>;

const pageSchema = z.object({
  items: z.array(documentSchema),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
});

export type DocumentPage = z.infer<typeof pageSchema>;

export async function listDocuments(offset: number, limit = 20): Promise<DocumentPage> {
  const res = await apiFetch(`/v1/documents?limit=${limit}&offset=${offset}`);
  return pageSchema.parse(await res.json());
}

export async function signedDocumentUrl(id: string, download: boolean): Promise<string> {
  const res = await apiFetch(`/v1/documents/${id}/url?download=${download}`);
  return z.object({ url: z.url() }).parse(await res.json()).url;
}

export async function reprocessDocument(id: string): Promise<void> {
  await apiFetch(`/v1/documents/${id}/reprocess`, { method: "POST" });
}

export async function deleteDocument(id: string): Promise<void> {
  await apiFetch(`/v1/documents/${id}`, { method: "DELETE" });
}
