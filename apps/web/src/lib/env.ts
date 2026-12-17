import "server-only";

import { z } from "zod";

/**
 * Variables de entorno exclusivas del servidor. Ninguna lleva el prefijo
 * NEXT_PUBLIC_, así que nunca se incrustan en el JavaScript del navegador.
 *
 * Se validan de forma perezosa (en la primera petición que las usa) y no al
 * compilar: la misma imagen Docker sirve para cualquier entorno.
 */
const serverEnvSchema = z.object({
  API_INTERNAL_URL: z.url().default("http://localhost:8000"),
  SUPABASE_URL: z.url(),
  SUPABASE_PUBLISHABLE_KEY: z.string().min(1),
  SITE_URL: z.url().default("http://localhost:3000"),
});

export type ServerEnv = z.infer<typeof serverEnvSchema>;

let cached: ServerEnv | undefined;

export function serverEnv(): ServerEnv {
  cached ??= serverEnvSchema.parse({
    API_INTERNAL_URL: process.env.API_INTERNAL_URL,
    SUPABASE_URL: process.env.SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY: process.env.SUPABASE_PUBLISHABLE_KEY,
    SITE_URL: process.env.SITE_URL,
  });
  return cached;
}
