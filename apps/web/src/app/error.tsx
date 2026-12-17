"use client";

import { CircleAlert, RotateCw } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";

/** Error global (incluye fallos al cargar el shell de la aplicación). */
export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <main className="grid min-h-svh place-items-center px-4">
      <div role="alert" className="grid max-w-md justify-items-center gap-3 text-center">
        <CircleAlert className="size-6 text-destructive" aria-hidden="true" />
        <h1 className="text-xl font-semibold">Algo no ha ido bien</h1>
        <p className="text-sm text-muted-foreground">
          No hemos podido completar la petición. Si el problema continúa, consulta el{" "}
          <Link href="/estado" className="underline underline-offset-4">
            estado del servicio
          </Link>
          .
        </p>
        {error.digest ? (
          <p className="font-mono text-xs text-muted-foreground">Referencia: {error.digest}</p>
        ) : null}
        <div className="mt-2 flex gap-2">
          <Button variant="outline" onClick={reset}>
            <RotateCw aria-hidden="true" />
            Reintentar
          </Button>
          <Button asChild>
            <Link href="/">Ir al inicio</Link>
          </Button>
        </div>
      </div>
    </main>
  );
}
