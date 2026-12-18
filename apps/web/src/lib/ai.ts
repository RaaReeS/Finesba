/** Textos del proveedor de IA (compartidos por servidor y cliente). */

export const AI_PROVIDER_IDS = ["rules", "ollama", "openai", "gemini"] as const;
export type AiProviderId = (typeof AI_PROVIDER_IDS)[number];

const ENGINE: Record<string, string> = {
  rules: "reglas",
  ollama: "Ollama",
  openai: "OpenAI",
  gemini: "Gemini",
};

const SOURCE: Record<string, string> = {
  pdf_text: "el texto del PDF",
  ocr: "reconocimiento de texto (OCR)",
  mixed: "el texto del PDF y OCR",
};

export const FALLBACK_REASONS: Record<string, string> = {
  not_configured: "ese proveedor ya no está configurado en el servidor",
  no_consent: "falta tu consentimiento",
  budget: "se alcanzó el límite de gasto del mes",
  daily_limit: "se alcanzó el máximo de facturas del día",
  unavailable: "el servicio no respondió",
  rejected: "el servicio rechazó la petición",
  invalid_output: "la respuesta no era válida",
};

/** «Leída con el texto del PDF y OpenAI (modelo)». */
export function extractionLabel(e: {
  provider: string;
  model: string | null;
  text_source: string;
}) {
  const engine = ENGINE[e.provider] ?? e.provider;
  const model = e.provider !== "rules" && e.model ? ` (${e.model})` : "";
  return `Leída con ${SOURCE[e.text_source] ?? "el texto del documento"} y ${engine}${model}`;
}

/** Aviso cuando no se pudo usar el proveedor elegido; null si no hace falta. */
export function fallbackNote(e: {
  requested_provider?: string | null;
  fallback_reason?: string | null;
}): string | null {
  if (!e.fallback_reason || !e.requested_provider) return null;
  const engine = ENGINE[e.requested_provider] ?? e.requested_provider;
  const reason = FALLBACK_REASONS[e.fallback_reason] ?? "no se pudo usar";
  return `Elegiste ${engine}, pero ${reason}: se ha leído con reglas.`;
}

/**
 * Coste aproximado de una factura con un proveedor de pago, con un supuesto
 * explícito (2.000 tokens de entrada y 500 de salida). Solo orientativo.
 */
export const TYPICAL_TOKENS = { input: 2000, output: 500 };

export function typicalCostEur(inputPerMtok: string, outputPerMtok: string): number {
  return (
    (TYPICAL_TOKENS.input * Number(inputPerMtok) + TYPICAL_TOKENS.output * Number(outputPerMtok)) /
    1_000_000
  );
}
