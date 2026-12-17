"use server";

import { refresh } from "next/cache";
import { z } from "zod";

import { ApiError } from "@/lib/api/client";
import { deleteDocument, reprocessDocument } from "@/lib/api/documents";

export type ActionResult = { ok: true } | { ok: false; message: string };

export async function deleteDocumentAction(id: string): Promise<ActionResult> {
  if (!z.uuid().safeParse(id).success) return { ok: false, message: "Documento no válido." };
  try {
    await deleteDocument(id);
  } catch (error) {
    if (error instanceof ApiError) return { ok: false, message: error.message };
    throw error;
  }
  refresh(); // vuelve a pintar el historial sin el documento eliminado
  return { ok: true };
}

export async function reprocessDocumentAction(id: string): Promise<ActionResult> {
  if (!z.uuid().safeParse(id).success) return { ok: false, message: "Documento no válido." };
  try {
    await reprocessDocument(id);
  } catch (error) {
    if (error instanceof ApiError) return { ok: false, message: error.message };
    throw error;
  }
  refresh();
  return { ok: true };
}
