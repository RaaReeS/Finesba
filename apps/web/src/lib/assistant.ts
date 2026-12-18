/** Asistente: esquema de la respuesta y textos (compartidos por servidor y cliente). */

import { z } from "zod";

import { FALLBACK_REASONS } from "@/lib/ai";

export const QUESTION_MAX = 300;

export const assistantAnswerSchema = z.object({
  question: z.string(),
  tool: z.string().nullable(),
  text: z.string(),
  period: z.object({ start: z.string(), end: z.string(), label: z.string() }).nullable(),
  figures: z.array(z.object({ label: z.string(), value: z.string() })),
  references: z.array(
    z.object({
      id: z.uuid(),
      supplier_name: z.string().nullable(),
      invoice_number: z.string().nullable(),
      issue_date: z.string().nullable(),
      due_date: z.string().nullable(),
      total: z.string().nullable(),
      currency: z.string(),
    }),
  ),
  total_references: z.number().int(),
  notes: z.array(z.string()),
  suggestions: z.array(z.string()),
  engine: z.string(),
  requested_engine: z.string(),
  fallback_reason: z.string().nullable(),
});

export type AssistantAnswer = z.infer<typeof assistantAnswerSchema>;

const ENGINE: Record<string, string> = {
  rules: "reglas",
  ollama: "Ollama",
  openai: "OpenAI",
  gemini: "Gemini",
};

export const SUGGESTIONS = [
  "¿Cuánto he gastado este mes?",
  "¿Qué facturas tengo pendientes de pago?",
  "¿Qué facturas vencen esta semana?",
  "¿Qué proveedor me ha costado más este año?",
  "¿Cuánto IVA soportado tengo este trimestre?",
  "¿Qué categorías han aumentado respecto al mes pasado?",
];

/** «Pregunta interpretada con reglas · cifras calculadas por Finesba». */
export function engineLabel(a: Pick<AssistantAnswer, "engine" | "tool">): string {
  const engine = ENGINE[a.engine] ?? a.engine;
  if (a.tool === null) return `Pregunta interpretada con ${engine}`;
  return `Pregunta interpretada con ${engine} · cifras calculadas por Finesba con tus datos`;
}

/** Aviso cuando la persona eligió un modelo y no se pudo usar; null si no hace falta. */
export function assistantFallbackNote(
  a: Pick<AssistantAnswer, "requested_engine" | "fallback_reason">,
): string | null {
  if (!a.fallback_reason) return null;
  const engine = ENGINE[a.requested_engine] ?? a.requested_engine;
  const reason = FALLBACK_REASONS[a.fallback_reason] ?? "no se pudo usar";
  return `Las reglas no entendieron la pregunta y no se pudo usar ${engine}: ${reason}.`;
}
