"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import {
  createSupplier,
  deleteSupplier,
  type SupplierDetail,
  type SupplierForm,
  updateSupplier,
} from "@/lib/api/catalog";
import { ApiError } from "@/lib/api/client";
import { fieldErrorsFrom } from "@/lib/api/field-errors";

export type SupplierActionResult =
  | { ok: true; supplier: SupplierDetail }
  | {
      ok: false;
      code: string;
      message: string;
      fieldErrors?: Record<string, string>;
      /** Si ya existe un proveedor con ese NIF, su id (para enlazarlo). */
      existingId?: string;
    };

const formSchema = z.object({
  name: z.string().max(400),
  tax_id: z.string().max(60),
  iban: z.string().max(80),
  email: z.string().max(300),
  phone: z.string().max(60),
  address: z.string().max(1000),
  notes: z.string().max(4000),
  default_category_id: z.union([z.uuid(), z.literal("")]),
});

function failure(error: unknown): SupplierActionResult {
  if (!(error instanceof ApiError)) throw error;
  const existing = z
    .array(z.object({ supplier_id: z.uuid() }))
    .catch([])
    .parse(error.details ?? [])[0]?.supplier_id;
  return {
    ok: false,
    code: error.code,
    message: error.code === "validation_error" ? "Revisa los campos marcados." : error.message,
    fieldErrors:
      error.code === "supplier_exists"
        ? { tax_id: "Ya tienes un proveedor con ese NIF/CIF." }
        : fieldErrorsFrom(error),
    existingId: existing,
  };
}

const invalid = { ok: false, code: "invalid", message: "Datos no válidos." } as const;

export async function createSupplierAction(form: SupplierForm): Promise<SupplierActionResult> {
  const parsed = formSchema.safeParse(form);
  if (!parsed.success) return invalid;
  try {
    return { ok: true, supplier: await createSupplier(parsed.data) };
  } catch (error) {
    return failure(error);
  }
}

export async function updateSupplierAction(
  id: string,
  form: SupplierForm,
  updatedAt: string,
): Promise<SupplierActionResult> {
  const parsed = formSchema.safeParse(form);
  if (!parsed.success || !z.uuid().safeParse(id).success) return invalid;
  try {
    const supplier = await updateSupplier(id, parsed.data, updatedAt);
    refresh();
    return { ok: true, supplier };
  } catch (error) {
    return failure(error);
  }
}

export async function deleteSupplierAction(id: string): Promise<{ ok: false; message: string }> {
  if (!z.uuid().safeParse(id).success) return { ok: false, message: "Proveedor no válido." };
  try {
    await deleteSupplier(id);
  } catch (error) {
    if (error instanceof ApiError) return { ok: false, message: error.message };
    throw error;
  }
  redirect("/proveedores?aviso=proveedor-eliminado");
}
