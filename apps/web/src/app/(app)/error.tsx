"use client";

import { CircleAlert, RotateCw } from "lucide-react";

import { Button } from "@/components/ui/button";

/** Error al cargar una pantalla privada: explica qué ocurre y permite reintentar. */
export default function AppError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div
      role="alert"
      className="grid place-items-center gap-3 rounded-xl border px-6 py-14 text-center"
    >
      <CircleAlert className="size-6 text-destructive" aria-hidden="true" />
      <h1 className="font-medium">No se ha podido cargar esta página</h1>
      <p className="max-w-md text-sm text-muted-foreground">
        Puede ser un problema temporal de conexión con el servidor. Inténtalo de nuevo en unos
        segundos.
      </p>
      {error.digest ? (
        <p className="font-mono text-xs text-muted-foreground">Referencia: {error.digest}</p>
      ) : null}
      <Button variant="outline" onClick={reset} className="mt-2">
        <RotateCw aria-hidden="true" />
        Reintentar
      </Button>
    </div>
  );
}
