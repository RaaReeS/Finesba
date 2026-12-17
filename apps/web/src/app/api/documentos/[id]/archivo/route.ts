import { type NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { ApiError } from "@/lib/api/client";
import { signedDocumentUrl } from "@/lib/api/documents";
import { serverEnv } from "@/lib/env";

/**
 * Abre (o descarga con `?descargar=1`) un documento. Pide al API una URL
 * firmada de corta duración en el momento del clic y redirige a ella: los
 * enlaces de la página no caducan y la URL firmada no queda en el HTML.
 */
export async function GET(request: NextRequest, ctx: RouteContext<"/api/documentos/[id]/archivo">) {
  const { id } = await ctx.params;
  if (!z.uuid().safeParse(id).success) return notFound();
  const download = request.nextUrl.searchParams.get("descargar") === "1";

  try {
    const url = await signedDocumentUrl(id, download);
    const response = NextResponse.redirect(url, 302);
    response.headers.set("Cache-Control", "no-store");
    response.headers.set("Referrer-Policy", "no-referrer");
    return response;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      const login = new URL("/iniciar-sesion", serverEnv().SITE_URL);
      login.searchParams.set("next", "/facturas/subir");
      return NextResponse.redirect(login, 302);
    }
    if (error instanceof ApiError && error.status === 404) return notFound();
    throw error;
  }
}

function notFound() {
  return new NextResponse("Documento no encontrado.", {
    status: 404,
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}
