import "server-only";

import { apiFetch } from "@/lib/api/client";
import { assistantAnswerSchema, type AssistantAnswer } from "@/lib/assistant";

export async function askAssistant(question: string): Promise<AssistantAnswer> {
  const res = await apiFetch("/v1/assistant/ask", {
    method: "POST",
    body: JSON.stringify({ question }),
  });
  return assistantAnswerSchema.parse(await res.json());
}
