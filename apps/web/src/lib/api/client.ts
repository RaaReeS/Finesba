import "server-only";

import { serverEnv } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/** Error devuelto por el API con el formato estándar `{ error: { code, message } }`. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string,
    readonly details?: unknown[],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type ApiErrorBody = {
  error?: { code?: string; message?: string; request_id?: string; details?: unknown[] };
};

/**
 * Llama al API de Finesba en nombre del usuario actual.
 * Se ejecuta solo en el servidor: el token viaja de Next.js al API y nunca se
 * expone al JavaScript del navegador.
 */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const supabase = await createSupabaseServerClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();
  if (!session) throw new ApiError(401, "unauthorized", "Debes iniciar sesión para continuar.");

  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${session.access_token}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${serverEnv().API_INTERNAL_URL}${path}`, {
      ...init,
      headers,
      cache: "no-store",
      signal: init.signal ?? AbortSignal.timeout(15_000),
    });
  } catch {
    throw new ApiError(503, "api_unreachable", "No se puede conectar con el servidor.");
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ApiErrorBody;
    throw new ApiError(
      response.status,
      body.error?.code ?? "http_error",
      body.error?.message ?? "Se ha producido un error inesperado.",
      body.error?.request_id,
      body.error?.details,
    );
  }
  return response;
}
