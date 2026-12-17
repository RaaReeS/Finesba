/**
 * Reglas de subida compartidas por el navegador y el servidor de Next.js.
 *
 * La validación del navegador solo mejora la experiencia (avisa antes de
 * subir): la validación que cuenta es la del API, que inspecciona el contenido
 * real del archivo. Los límites deben coincidir con los del API.
 */

export const MAX_UPLOAD_BYTES = 15 * 1024 * 1024;
export const MAX_FILES_PER_BATCH = 20;
export const ACCEPTED_TYPES = {
  "application/pdf": [".pdf"],
  "image/jpeg": [".jpg", ".jpeg"],
  "image/png": [".png"],
} as const;

const ACCEPTED_EXTENSIONS: readonly string[] = Object.values(ACCEPTED_TYPES).flat();

export function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot === -1 ? "" : name.slice(dot).toLowerCase();
}

/** Devuelve el motivo de rechazo, o null si el archivo puede intentar subirse. */
export function clientFileError(file: { name: string; size: number }): string | null {
  if (!ACCEPTED_EXTENSIONS.includes(extensionOf(file.name))) {
    return "Formato no admitido. Sube facturas en PDF, JPG o PNG.";
  }
  if (file.size === 0) return "El archivo está vacío.";
  if (file.size > MAX_UPLOAD_BYTES) return "El archivo supera el tamaño máximo de 15 MB.";
  return null;
}

const sizeFormat = new Intl.NumberFormat("es-ES", { maximumFractionDigits: 1 });

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${sizeFormat.format(bytes / 1024)} KB`;
  return `${sizeFormat.format(bytes / (1024 * 1024))} MB`;
}

export type InvoiceStatus =
  "pending_processing" | "processing" | "failed" | "needs_review" | "validated";

export const STATUS_LABELS: Record<InvoiceStatus, string> = {
  pending_processing: "En cola",
  processing: "Procesando",
  failed: "Error al procesar",
  needs_review: "Pendiente de revisión",
  validated: "Confirmada",
};
