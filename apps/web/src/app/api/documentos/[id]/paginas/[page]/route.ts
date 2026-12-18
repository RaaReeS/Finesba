import { type NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { ApiError, apiFetch } from "@/lib/api/client";

/**
 * Imagen JPEG de una página del documento para el visor de la revisión.
 * La genera el API (que comprueba el acceso); aquí solo se reenvía.
 */
export async function GET(
  request: NextRequest,
  ctx: RouteContext<"/api/documentos/[id]/paginas/[page]">,
) {
  const { id, page } = await ctx.params;
  const pageNumber = Number(page);
  if (!z.uuid().safeParse(id).success || !Number.isInteger(pageNumber) || pageNumber < 1) {
    return notFound();
  }
  const zoom = request.nextUrl.searchParams.get("zoom") === "2" ? 2 : 1;
  const requested = Number(request.nextUrl.searchParams.get("girar"));
  const rotate = [90, 180, 270].includes(requested) ? requested : 0;
  try {
    const res = await apiFetch(
      `/v1/documents/${id}/pages/${pageNumber}?zoom=${zoom}&rotate=${rotate}`,
      {
        signal: AbortSignal.timeout(60_000),
      },
    );
    return new NextResponse(res.body, {
      headers: {
        "Content-Type": "image/jpeg",
        // Privada: el navegador puede reutilizarla, ninguna caché compartida.
        "Cache-Control": "private, max-age=600",
      },
    });
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 401)) {
      return notFound();
    }
    throw error;
  }
}

function notFound() {
  return new NextResponse("Página no encontrada.", {
    status: 404,
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}
