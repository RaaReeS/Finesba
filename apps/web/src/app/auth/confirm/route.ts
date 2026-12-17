import type { EmailOtpType } from "@supabase/supabase-js";
import { type NextRequest, NextResponse } from "next/server";

import { safeNextPath } from "@/lib/auth/redirect";
import { serverEnv } from "@/lib/env";
import { createSupabaseServerClient } from "@/lib/supabase/server";

const ALLOWED_TYPES: EmailOtpType[] = ["email", "signup", "recovery", "email_change"];

/**
 * Destino de los enlaces de los correos (confirmación, recuperación, cambio de correo).
 * Verifica el token de un solo uso y crea la sesión en cookies.
 *
 * Las redirecciones se construyen con SITE_URL y no con request.url: detrás de
 * un proxy o en Docker, la URL interna (p. ej. http://0.0.0.0:3000) no es la
 * que ve el usuario.
 */
export async function GET(request: NextRequest) {
  const { searchParams } = request.nextUrl;
  const tokenHash = searchParams.get("token_hash");
  const type = searchParams.get("type") as EmailOtpType | null;
  const next = safeNextPath(searchParams.get("next"));

  if (tokenHash && type && ALLOWED_TYPES.includes(type)) {
    const supabase = await createSupabaseServerClient();
    const { error } = await supabase.auth.verifyOtp({ type, token_hash: tokenHash });
    if (!error) {
      const url = new URL(next, serverEnv().SITE_URL);
      if (type === "email" || type === "signup") url.searchParams.set("aviso", "correo-confirmado");
      return NextResponse.redirect(url);
    }
  }

  const url = new URL("/iniciar-sesion", serverEnv().SITE_URL);
  url.searchParams.set("error", "enlace-invalido");
  return NextResponse.redirect(url);
}
