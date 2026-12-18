"use server";

import { refresh } from "next/cache";
import { z } from "zod";

import { ApiError } from "@/lib/api/client";
import { type BulkAction, bulkUpdateInvoices } from "@/lib/api/invoices";

export type BulkResult =
  { ok: true; updated: number; skipped: number } | { ok: false; message: string };

const bulkSchema = z.object({
  ids: z.array(z.uuid()).min(1).max(100),
  action: z.enum(["set_category", "add_tag", "remove_tag", "mark_paid", "mark_pending"]),
  category_id: z.uuid().nullable().optional(),
  tag: z.string().max(60).optional(),
  paid_at: z.iso.date().optional(),
});

export async function bulkInvoicesAction(input: {
  ids: string[];
  action: BulkAction;
  category_id?: string | null;
  tag?: string;
  paid_at?: string;
}): Promise<BulkResult> {
  const parsed = bulkSchema.safeParse(input);
  if (!parsed.success) return { ok: false, message: "Revisa los datos de la acción." };
  try {
    const result = await bulkUpdateInvoices(parsed.data);
    refresh(); // vuelve a pintar el listado con los cambios
    return { ok: true, ...result };
  } catch (error) {
    if (error instanceof ApiError) {
      const detail = error.status === 422 ? "Revisa los datos de la acción." : error.message;
      return { ok: false, message: detail };
    }
    throw error;
  }
}
