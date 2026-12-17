import { createServerClient } from "@supabase/ssr";
import { type NextRequest, NextResponse } from "next/server";

import { serverEnv } from "@/lib/env";
import { authCookieOptions } from "@/lib/supabase/cookie-options";

/** Rutas que exigen sesión iniciada. */
const PROTECTED_PREFIXES = ["/panel", "/cuenta", "/facturas"];
/** Rutas solo para visitantes (si ya hay sesión, se redirige al panel). */
const GUEST_ONLY = ["/iniciar-sesion", "/registro"];

function matches(pathname: string, prefixes: string[]) {
  return prefixes.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/**
 * Renueva la sesión (si el token ha caducado) y protege rutas antes de renderizar.
 * `getClaims()` verifica la firma del JWT con las claves públicas de Supabase:
 * no basta con que exista una cookie.
 */
export async function updateSession(request: NextRequest) {
  let response = NextResponse.next({ request });

  const supabase = createServerClient(
    serverEnv().SUPABASE_URL,
    serverEnv().SUPABASE_PUBLISHABLE_KEY,
    {
      cookieOptions: authCookieOptions,
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet, headers) {
          for (const { name, value } of cookiesToSet) request.cookies.set(name, value);
          response = NextResponse.next({ request });
          for (const { name, value, options } of cookiesToSet) {
            response.cookies.set(name, value, options);
          }
          // Evita que una CDN cachee respuestas con cookies de sesión.
          for (const [key, value] of Object.entries(headers ?? {})) {
            response.headers.set(key, value);
          }
        },
      },
    },
  );

  const { data } = await supabase.auth.getClaims();
  const isAuthenticated = Boolean(data?.claims);
  const { pathname, search } = request.nextUrl;

  if (!isAuthenticated && matches(pathname, PROTECTED_PREFIXES)) {
    const url = new URL("/iniciar-sesion", serverEnv().SITE_URL);
    url.searchParams.set("next", pathname + search);
    return redirectWithCookies(url, response);
  }

  if (isAuthenticated && matches(pathname, GUEST_ONLY)) {
    const url = new URL("/panel", serverEnv().SITE_URL);
    return redirectWithCookies(url, response);
  }

  return response;
}

/** Una redirección debe conservar las cookies renovadas, o la sesión se perdería. */
function redirectWithCookies(url: URL, from: NextResponse) {
  const redirect = NextResponse.redirect(url);
  for (const cookie of from.cookies.getAll()) redirect.cookies.set(cookie);
  return redirect;
}
