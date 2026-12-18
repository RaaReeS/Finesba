"use server";

import { refresh } from "next/cache";
import { z } from "zod";

import { createCategory, deleteCategory, updateCategory } from "@/lib/api/catalog";
import { ApiError } from "@/lib/api/client";
import { fieldErrorsFrom } from "@/lib/api/field-errors";

export type CategoryActionResult =
  { ok: true } | { ok: false; message: string; fieldErrors?: Record<string, string> };

const color = z
  .string()
  .regex(/^#[0-9a-fA-F]{6}$/)
  .nullable();

function failure(error: unknown): CategoryActionResult {
  if (!(error instanceof ApiError)) throw error;
  const fieldErrors =
    error.code === "category_exists" ? { name: error.message } : fieldErrorsFrom(error);
  return { ok: false, message: error.message, fieldErrors };
}

export async function createCategoryAction(
  name: string,
  colorValue: string | null,
): Promise<CategoryActionResult> {
  if (!z.string().max(200).safeParse(name).success || !color.safeParse(colorValue).success) {
    return { ok: false, message: "Datos no válidos." };
  }
  try {
    await createCategory(name, colorValue);
  } catch (error) {
    return failure(error);
  }
  refresh();
  return { ok: true };
}

export async function updateCategoryAction(
  id: string,
  name: string,
  colorValue: string | null,
): Promise<CategoryActionResult> {
  if (
    !z.uuid().safeParse(id).success ||
    !z.string().max(200).safeParse(name).success ||
    !color.safeParse(colorValue).success
  ) {
    return { ok: false, message: "Datos no válidos." };
  }
  try {
    await updateCategory(id, { name, color: colorValue });
  } catch (error) {
    return failure(error);
  }
  refresh();
  return { ok: true };
}

export async function deleteCategoryAction(id: string): Promise<CategoryActionResult> {
  if (!z.uuid().safeParse(id).success) return { ok: false, message: "Categoría no válida." };
  try {
    await deleteCategory(id);
  } catch (error) {
    return failure(error);
  }
  refresh();
  return { ok: true };
}
