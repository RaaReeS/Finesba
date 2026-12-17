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

export const documentSchema = z.object({
  id: z.uuid(),
  original_filename: z.string(),
  mime_type: z.string(),
  size_bytes: z.number().int(),
  page_count: z.number().int().nullable(),
  created_at: z.string(),
  invoice_id: z.uuid().nullable(),
  status: statusSchema.nullable(),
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

export async function deleteDocument(id: string): Promise<void> {
  await apiFetch(`/v1/documents/${id}`, { method: "DELETE" });
}
