import "server-only";

import { z } from "zod";

/**
 * Variables de entorno exclusivas del servidor, validadas al arrancar.
 * Nunca deben importarse desde componentes cliente (lo impide `server-only`).
 */
const serverEnvSchema = z.object({
  API_INTERNAL_URL: z.url().default("http://localhost:8000"),
});

export const serverEnv = serverEnvSchema.parse({
  API_INTERNAL_URL: process.env.API_INTERNAL_URL,
});
