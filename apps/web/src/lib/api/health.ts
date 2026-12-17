import "server-only";

import { connection } from "next/server";
import { z } from "zod";

import { serverEnv } from "@/lib/env";

const checkSchema = z.object({
  status: z.enum(["ok", "error", "disabled"]),
  detail: z.string().nullable().optional(),
});

const readinessSchema = z.object({
  status: z.enum(["ok", "degraded"]),
  version: z.string(),
  environment: z.string(),
  checks: z.record(z.string(), checkSchema),
});

export type Readiness = z.infer<typeof readinessSchema>;

export type HealthResult =
  { reachable: true; data: Readiness } | { reachable: false; error: string };

/** Consulta el estado real del backend (no se cachea: cada petición pregunta al API). */
export async function fetchApiReadiness(): Promise<HealthResult> {
  // Siempre en tiempo de petición: nunca se incluye en el HTML prerenderizado.
  await connection();
  try {
    const res = await fetch(`${serverEnv().API_INTERNAL_URL}/health/ready`, {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    const json: unknown = await res.json();
    return { reachable: true, data: readinessSchema.parse(json) };
  } catch (error) {
    const message = error instanceof Error ? error.message : "Error desconocido";
    return { reachable: false, error: message };
  }
}
