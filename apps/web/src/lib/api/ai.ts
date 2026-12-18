import "server-only";

import { z } from "zod";

import { apiFetch } from "@/lib/api/client";
import { AI_PROVIDER_IDS, type AiProviderId } from "@/lib/ai";

const providerId = z.enum(AI_PROVIDER_IDS);

export const aiSettingsSchema = z.object({
  provider: providerId,
  consent_at: z.string().nullable(),
  demo: z.boolean(),
  providers: z.array(
    z.object({
      id: providerId,
      label: z.string(),
      external: z.boolean(),
      available: z.boolean(),
      model: z.string().nullable(),
      eur_per_mtok_input: z.string().nullable(),
      eur_per_mtok_output: z.string().nullable(),
    }),
  ),
  usage: z.object({
    documents_today: z.number().int(),
    daily_limit: z.number().int(),
    documents_month: z.number().int(),
    questions_month: z.number().int(),
    cost_month_eur: z.string(),
    budget_eur: z.string(),
  }),
});

export type AiSettings = z.infer<typeof aiSettingsSchema>;

export async function getAiSettings(): Promise<AiSettings> {
  const res = await apiFetch("/v1/me/ai");
  return aiSettingsSchema.parse(await res.json());
}

export async function updateAiSettings(provider: AiProviderId, consent: boolean) {
  const res = await apiFetch("/v1/me/ai", {
    method: "PUT",
    body: JSON.stringify({ provider, consent }),
  });
  return aiSettingsSchema.parse(await res.json());
}
