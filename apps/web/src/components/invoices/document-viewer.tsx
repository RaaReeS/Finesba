"use client";

import { ExternalLink, FileWarning, RotateCw, RotateCwSquare, ZoomIn, ZoomOut } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

type Props = { documentId: string; filename: string; pageCount: number };

/**
 * Visor del documento original. Cada página es una imagen que genera el API
 * (funciona igual en todos los navegadores, también en móvil).
 */
export function DocumentViewer({ documentId, filename, pageCount }: Props) {
  const [zoom, setZoom] = useState<1 | 2>(1);
  // Escaneos o fotos de lado: el API devuelve la página ya girada (sentido horario).
  const [rotation, setRotation] = useState<0 | 90 | 180 | 270>(0);
  const pages = Array.from({ length: pageCount }, (_, i) => i + 1);

  return (
    <section
      aria-label="Documento original"
      className="flex h-full min-h-0 flex-col rounded-xl border bg-muted/40"
    >
      <div className="flex items-center justify-between gap-2 border-b bg-card px-3 py-2">
        <p className="min-w-0 truncate text-sm font-medium" title={filename}>
          {filename}
          <span className="ml-2 font-normal text-muted-foreground">
            {pageCount} {pageCount === 1 ? "página" : "páginas"}
          </span>
        </p>
        <div className="flex shrink-0 items-center gap-0.5">
          <Button
            variant="ghost"
            size="icon"
            className="size-8"
            onClick={() => setZoom(zoom === 1 ? 2 : 1)}
            aria-label={zoom === 1 ? "Ampliar el documento" : "Reducir el documento"}
            aria-pressed={zoom === 2}
          >
            {zoom === 1 ? <ZoomIn aria-hidden="true" /> : <ZoomOut aria-hidden="true" />}
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="size-8"
            onClick={() => setRotation((r) => ((r + 90) % 360) as typeof r)}
            aria-label={`Girar el documento 90° (ahora ${rotation}°)`}
          >
            <RotateCwSquare aria-hidden="true" />
          </Button>
          <Button asChild variant="ghost" size="icon" className="size-8">
            <a
              href={`/api/documentos/${documentId}/archivo`}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Abrir el archivo original en una pestaña nueva"
            >
              <ExternalLink aria-hidden="true" />
            </a>
          </Button>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto p-3">
        <div className="grid gap-3" style={{ width: zoom === 2 ? "200%" : "100%" }}>
          {pages.map((page) => (
            <PageImage
              key={`${page}-${zoom}-${rotation}`}
              src={`/api/documentos/${documentId}/paginas/${page}?zoom=${zoom}${rotation ? `&girar=${rotation}` : ""}`}
              alt={`Página ${page} de ${pageCount} de ${filename}`}
            />
          ))}
        </div>
      </div>
    </section>
  );
}

function PageImage({ src, alt }: { src: string; alt: string }) {
  const [state, setState] = useState<"loading" | "loaded" | "error">("loading");
  const [attempt, setAttempt] = useState(0);

  if (state === "error") {
    return (
      <div className="grid aspect-[1/1.414] place-items-center rounded-md border border-dashed bg-card p-6 text-center text-sm text-muted-foreground">
        <div className="grid justify-items-center gap-2">
          <FileWarning className="size-5" aria-hidden="true" />
          <p>No se ha podido cargar la página.</p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setAttempt(attempt + 1);
              setState("loading");
            }}
          >
            <RotateCw aria-hidden="true" />
            Reintentar
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="relative">
      {state === "loading" ? (
        <Skeleton className="absolute inset-0 aspect-[1/1.414] w-full" aria-hidden="true" />
      ) : null}
      {/* Imagen privada generada al vuelo: no se puede optimizar con next/image. */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={attempt ? `${src}&reintento=${attempt}` : src}
        alt={alt}
        loading="lazy"
        // La imagen se renderiza en el servidor y puede terminar de cargar antes de que
        // React se hidrate: en ese caso onLoad no llega y hay que mirar `complete`.
        ref={(img) => {
          if (img?.complete && state === "loading") {
            setState(img.naturalWidth > 0 ? "loaded" : "error");
          }
        }}
        onLoad={() => setState("loaded")}
        onError={() => setState("error")}
        className="block w-full rounded-md bg-white shadow-sm ring-1 ring-black/5"
        style={state === "loading" ? { minHeight: "24rem" } : undefined}
      />
    </div>
  );
}
