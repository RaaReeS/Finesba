"use server";

import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { z } from "zod";

import { serverEnv } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export type DemoState = { status: "idle" | "error"; message?: string };

const accountSchema = z.object({ email: z.email(), password: z.string().min(8) });

/** IP del visitante según el proxy (para el límite de demos por visitante). */
async function clientIp(): Promise<string> {
  const h = await headers();
  const forwarded = h.get("x-forwarded-for")?.split(",")[0]?.trim();
  return (forwarded || h.get("x-real-ip") || "desconocido").slice(0, 100);
}

/**
 * Crea una cuenta de demostración e inicia sesión con ella.
 * Las credenciales van del API a este servidor y de aquí a Supabase: nunca al navegador.
 */
export async function startDemoAction(): Promise<DemoState> {
  let response: Response;
  try {
    response = await fetch(`${serverEnv().API_INTERNAL_URL}/v1/demo/sessions`, {
      method: "POST",
      headers: { "X-Client-IP": await clientIp() },
      cache: "no-store",
      signal: AbortSignal.timeout(60_000),
    });
  } catch {
    return {
      status: "error",
      message: "No se puede conectar con el servidor. Inténtalo más tarde.",
    };
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { error?: { message?: string } };
    return {
      status: "error",
      message: body.error?.message ?? "No se ha podido preparar la demostración.",
    };
  }
  const parsed = accountSchema.safeParse(await response.json());
  if (!parsed.success) {
    return { status: "error", message: "No se ha podido preparar la demostración." };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.signInWithPassword(parsed.data);
  if (error) return { status: "error", message: "No se ha podido iniciar la demostración." };
  redirect("/panel");
}
