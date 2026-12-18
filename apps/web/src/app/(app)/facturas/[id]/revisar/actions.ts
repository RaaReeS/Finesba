"use server";

import { z } from "zod";

import { ApiError } from "@/lib/api/client";
import {
  checkInvoice,
  getInvoiceCounts,
  type InvoiceAlert,
  type InvoiceDetail,
  type InvoiceDraft,
  reopenInvoice,
  saveInvoice,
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

const TYPE_MESSAGES: Record<string, string> = {
  date_from_datetime_parsing: "Fecha no válida.",
  date_parsing: "Fecha no válida.",
  string_pattern_mismatch: "Formato no válido.",
  uuid_parsing: "Valor no válido.",
};

const alertSchema = z.object({
  code: z.string(),
  severity: z.enum(["info", "warning", "error"]),
  message: z.string(),
  field: z.string().nullable(),
  details: z.record(z.string(), z.unknown()),
});

const fieldDetailSchema = z.object({
  field: z.string(),
  type: z.string().nullish(),
  message: z.string().nullish(),
});

function failure(error: unknown): ActionFailure {
  if (!(error instanceof ApiError)) throw error;
  const result: ActionFailure = { ok: false, code: error.code, message: error.message };
  if (error.code === "validation_error") {
    result.fieldErrors = {};
    for (const raw of error.details ?? []) {
      const parsed = fieldDetailSchema.safeParse(raw);
      if (!parsed.success) continue;
      const field = parsed.data.field.replace(/^body\./, "");
      result.fieldErrors[field] =
        parsed.data.message || TYPE_MESSAGES[parsed.data.type ?? ""] || "Valor no válido.";
    }
  }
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
    return { ok: true, data: await saveInvoice(id, draft, updatedAt) };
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
    return { ok: true, data: await reopenInvoice(id, updatedAt) };
  } catch (error) {
    return failure(error);
  }
}
