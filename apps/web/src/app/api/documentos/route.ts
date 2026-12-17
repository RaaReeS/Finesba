import { type NextRequest, NextResponse } from "next/server";

import { ApiError, apiFetch } from "@/lib/api/client";
import { MAX_UPLOAD_BYTES } from "@/lib/documents/rules";

/**
 * Recibe un archivo del navegador y lo reenvía al API en streaming, sin
 * cargarlo entero en memoria. El navegador envía el archivo como cuerpo
 * binario (no FormData) con XMLHttpRequest para poder mostrar el progreso.
 *
 * Esta ruta no pasa por el proxy (que almacena en memoria hasta 10 MB del
 * cuerpo); la sesión la comprueba `apiFetch` y el token lo verifica el API.
 */
export async function POST(request: NextRequest) {
  // Protección CSRF: solo se aceptan peticiones de esta misma web. Además, la
  // cabecera personalizada X-Filename obliga a un navegador ajeno a hacer una
  // petición previa CORS, que esta ruta no autoriza.
  const origin = request.headers.get("origin");
  const host = request.headers.get("host");
  if (!origin || !host || new URL(origin).host !== host) {
    return errorResponse(403, "forbidden", "Origen no permitido.");
  }

  const filename = request.headers.get("x-filename");
  if (!filename || filename.length > 1024) {
    return errorResponse(400, "bad_request", "Falta el nombre del archivo.");
  }
  const length = Number(request.headers.get("content-length"));
  if (!Number.isInteger(length) || length <= 0) {
    return errorResponse(411, "length_required", "No se ha indicado el tamaño del archivo.");
  }
  if (length > MAX_UPLOAD_BYTES) {
    return errorResponse(413, "file_too_large", "El archivo supera el tamaño máximo de 15 MB.");
  }
  if (!request.body) return errorResponse(400, "bad_request", "No se ha recibido el archivo.");

  try {
    const res = await apiFetch("/v1/documents", {
      method: "POST",
      body: request.body,
      headers: {
        "Content-Type": request.headers.get("content-type") ?? "application/octet-stream",
        "Content-Length": String(length),
        "X-Filename": filename,
      },
      // Necesario para enviar un cuerpo en streaming con fetch.
      duplex: "half",
      signal: AbortSignal.timeout(120_000),
    } as RequestInit);
    return NextResponse.json(await res.json(), { status: res.status });
  } catch (error) {
    if (error instanceof ApiError) return errorResponse(error.status, error.code, error.message);
    throw error;
  }
}

function errorResponse(status: number, code: string, message: string) {
  return NextResponse.json({ error: { code, message } }, { status });
}
