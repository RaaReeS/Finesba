import { type NextRequest, NextResponse } from "next/server";

import { ApiError, apiFetch } from "@/lib/api/client";
import { serverEnv } from "@/lib/env";
import { exportApiQuery, exportFormHref, parseExportState } from "@/lib/exports/query";

/**
 * Descarga de una exportación. El formulario de /exportar (un GET normal, sin
 * JavaScript) y los enlaces de la tabla llegan aquí; el API genera el archivo con
 * el token de la sesión y aquí solo se reenvía.
 */
export async function GET(request: NextRequest) {
  const state = parseExportState(request.nextUrl.searchParams);
  const site = serverEnv().SITE_URL;
  try {
    const res = await apiFetch(`/v1/exports/invoices?${exportApiQuery(state)}`, {
      // Un informe grande tarda más que una consulta normal.
      signal: AbortSignal.timeout(120_000),
    });
    return new NextResponse(res.body, {
      headers: {
        "Content-Type": res.headers.get("Content-Type") ?? "application/octet-stream",
        "Content-Disposition": res.headers.get("Content-Disposition") ?? "attachment",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      const login = new URL("/iniciar-sesion", site);
      login.searchParams.set("next", "/exportar");
      return NextResponse.redirect(login, 303);
    }
    if (error instanceof ApiError && error.status === 422) {
      const code = error.code === "export_too_large" ? "demasiadas" : "invalida";
      return NextResponse.redirect(new URL(exportFormHref(state, code), site), 303);
    }
    throw error;
  }
}
