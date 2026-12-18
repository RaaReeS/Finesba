"use server";

import { refresh } from "next/cache";
import { z } from "zod";

import { ApiError } from "@/lib/api/client";
import { fieldErrorsFrom } from "@/lib/api/field-errors";
import {
  checkInvoice,
  getInvoiceCounts,
  type InvoiceAlert,
  type InvoiceDetail,
  type InvoiceDetailsPatch,
  type InvoiceDraft,
  reopenInvoice,
  saveInvoice,
  updateInvoiceDetails,
  validateInvoice,
} from "@/lib/api/invoices";

export type ActionFailure = {
  ok: false;
  code: string;
  message: string;
  /** Errores de formato por campo ("total", "taxes.0.base"). */
  fieldErrors?: Record<string, string>;
  /** Alertas que impiden confirmar (errores o avisos sin reconocer). */
  alerts?: InvoiceAlert[];
};

export type ActionResult<T> = { ok: true; data: T } | ActionFailure;

const alertSchema = z.object({
  code: z.string(),
  severity: z.enum(["info", "warning", "error"]),
  message: z.string(),
  field: z.string().nullable(),
  details: z.record(z.string(), z.unknown()),
});

function failure(error: unknown): ActionFailure {
  if (!(error instanceof ApiError)) throw error;
  const result: ActionFailure = { ok: false, code: error.code, message: error.message };
  result.fieldErrors = fieldErrorsFrom(error);
  if (error.code === "invoice_has_errors" || error.code === "warnings_not_acknowledged") {
    result.alerts = z
      .array(alertSchema)
      .catch([])
      .parse(error.details ?? []);
  }
  return result;
}

const invalid: ActionFailure = { ok: false, code: "invalid", message: "Factura no válida." };

export async function checkInvoiceAction(
  id: string,
  draft: InvoiceDraft,
  updatedAt: string,
): Promise<ActionResult<InvoiceAlert[]>> {
  if (!z.uuid().safeParse(id).success) return invalid;
  try {
    return { ok: true, data: await checkInvoice(id, draft, updatedAt) };
  } catch (error) {
    return failure(error);
  }
}

export async function saveInvoiceAction(
  id: string,
  draft: InvoiceDraft,
  updatedAt: string,
): Promise<ActionResult<InvoiceDetail>> {
  if (!z.uuid().safeParse(id).success) return invalid;
  try {
    const data = await saveInvoice(id, draft, updatedAt);
    refresh(); // actualiza el historial
    return { ok: true, data };
  } catch (error) {
    return failure(error);
  }
}

export async function validateInvoiceAction(
  id: string,
  draft: InvoiceDraft,
  updatedAt: string,
  acknowledgeWarnings: boolean,
): Promise<ActionResult<{ invoice: InvoiceDetail; nextReviewId: string | null }>> {
  if (!z.uuid().safeParse(id).success) return invalid;
  try {
    const invoice = await validateInvoice(id, draft, updatedAt, acknowledgeWarnings);
    const counts = await getInvoiceCounts();
    refresh();
    return { ok: true, data: { invoice, nextReviewId: counts.next_review_id } };
  } catch (error) {
    return failure(error);
  }
}

export async function reopenInvoiceAction(
  id: string,
  updatedAt: string,
): Promise<ActionResult<InvoiceDetail>> {
  if (!z.uuid().safeParse(id).success) return invalid;
  try {
    const data = await reopenInvoice(id, updatedAt);
    refresh();
    return { ok: true, data };
  } catch (error) {
    return failure(error);
  }
}

const detailsSchema = z.object({
  tags: z.array(z.string().max(60)).max(40).optional(),
  notes: z.string().max(4000).nullable().optional(),
  payment_status: z.enum(["pending", "paid"]).optional(),
  paid_at: z.iso.date().nullable().optional(),
  category_id: z.uuid().nullable().optional(),
});

export async function updateDetailsAction(
  id: string,
  patch: InvoiceDetailsPatch,
  updatedAt: string,
): Promise<ActionResult<InvoiceDetail>> {
  const parsed = detailsSchema.safeParse(patch);
  if (!z.uuid().safeParse(id).success || !parsed.success) return invalid;
  try {
    const data = await updateInvoiceDetails(id, parsed.data, updatedAt);
    refresh();
    return { ok: true, data };
  } catch (error) {
    return failure(error);
  }
}
