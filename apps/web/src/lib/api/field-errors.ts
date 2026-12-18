import { z } from "zod";

import type { ApiError } from "@/lib/api/client";

const TYPE_MESSAGES: Record<string, string> = {
  date_from_datetime_parsing: "Fecha no válida.",
  date_parsing: "Fecha no válida.",
  string_pattern_mismatch: "Formato no válido.",
  uuid_parsing: "Valor no válido.",
  missing: "Este campo es obligatorio.",
};

const fieldDetailSchema = z.object({
  field: z.string(),
  type: z.string().nullish(),
  message: z.string().nullish(),
});

/**
 * Errores de validación del API (422 `validation_error`) → mensaje por campo
 * ("total", "taxes.0.base"). Los mensajes del API nunca repiten el valor enviado.
 */
export function fieldErrorsFrom(error: ApiError): Record<string, string> | undefined {
  if (error.code !== "validation_error") return undefined;
  const result: Record<string, string> = {};
  for (const raw of error.details ?? []) {
    const parsed = fieldDetailSchema.safeParse(raw);
    if (!parsed.success) continue;
    const field = parsed.data.field.replace(/^body\./, "");
    result[field] ??=
      parsed.data.message || TYPE_MESSAGES[parsed.data.type ?? ""] || "Valor no válido.";
  }
  return result;
}
