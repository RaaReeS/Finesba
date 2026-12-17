import type { NextRequest } from "next/server";

import { updateSession } from "@/lib/supabase/proxy";

export async function proxy(request: NextRequest) {
  return updateSession(request);
}

export const config = {
  matcher: [
    // Todo salvo archivos estáticos, imágenes y los route handlers de /api: el
    // proxy almacena el cuerpo en memoria (máx. 10 MB) y truncaría las subidas.
    // Los route handlers comprueban la sesión por su cuenta.
    "/((?!api/|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};
