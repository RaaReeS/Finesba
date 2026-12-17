import "server-only";

import { createServerClient } from "@supabase/ssr";
import { io } from "next/cache";
import { cookies } from "next/headers";

import { serverEnv } from "@/lib/env";
import { authCookieOptions } from "@/lib/supabase/cookie-options";

/** Cliente de Supabase para Server Components, Server Actions y Route Handlers. */
export async function createSupabaseServerClient() {
  const cookieStore = await cookies();
  // El cliente lee la hora actual (caducidad del token) al inicializarse. Con
  // Cache Components hay que declararlo como E/S de la petición para que Next.js
  // no intente incluirlo en el HTML prerenderizado.
  await io();
  return createServerClient(serverEnv().SUPABASE_URL, serverEnv().SUPABASE_PUBLISHABLE_KEY, {
    cookieOptions: authCookieOptions,
    cookies: {
      getAll() {
        return cookieStore.getAll();
      },
      setAll(cookiesToSet) {
        try {
          for (const { name, value, options } of cookiesToSet) {
            cookieStore.set(name, value, options);
          }
        } catch {
          // Llamado desde un Server Component (no puede escribir cookies).
          // No es un problema: el proxy ya renueva la sesión en cada petición.
        }
      },
    },
  });
}
