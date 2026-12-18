"use client";

import { PencilLine, ScanText, SearchX } from "lucide-react";

import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { InvoiceDetail } from "@/lib/api/invoices";
import { cn } from "@/lib/utils";

const SOURCE_LABELS = {
  pdf_text: "texto del PDF",
  ocr: "reconocimiento de texto (OCR)",
  mixed: "texto del PDF y OCR",
} as const;

type Extraction = NonNullable<InvoiceDetail["extraction"]>;

/**
 * Indica de dónde sale el valor de un campo: leído del documento (con el
 * fragmento exacto), editado a mano o no encontrado. No es una "confianza":
 * es el origen, que se puede comprobar mirando el documento.
 */
export function FieldOrigin({
  extraction,
  evidenceKey,
  same,
  hasValue,
  extractedDisplay,
}: {
  extraction: Extraction | null;
  evidenceKey: string;
  /** El valor actual coincide con lo leído. */
  same: boolean;
  hasValue: boolean;
  /** Valor leído, ya formateado para mostrarlo si se ha editado. */
  extractedDisplay?: string | null;
}) {
  if (!extraction) return null;
  const evidence = extraction.evidence[evidenceKey];

  if (!evidence) {
    return hasValue ? (
      <Tag icon={PencilLine} className="text-primary">
        Añadido a mano
      </Tag>
    ) : (
      <Tag icon={SearchX} className="text-muted-foreground">
        No encontrado
      </Tag>
    );
  }

  const label = same ? "Leído" : "Editado";
  return (
    <Popover>
      <PopoverTrigger
        className={cn(
          "inline-flex items-center gap-1 rounded-sm text-xs font-medium underline-offset-2 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
          same ? "text-success" : "text-primary",
        )}
        aria-label={`${label}: ver de dónde sale este dato`}
      >
        {same ? (
          <ScanText className="size-3.5" aria-hidden="true" />
        ) : (
          <PencilLine className="size-3.5" aria-hidden="true" />
        )}
        {label}
      </PopoverTrigger>
      <PopoverContent className="w-80 text-sm" align="end">
        <p className="text-xs text-muted-foreground">
          Leído del documento ({SOURCE_LABELS[extraction.text_source]}), página {evidence.page}:
        </p>
        <blockquote className="mt-2 rounded-md border-l-2 border-primary bg-muted px-3 py-2 font-mono text-xs break-words whitespace-pre-wrap">
          {evidence.text}
        </blockquote>
        {!same && extractedDisplay ? (
          <p className="mt-2 text-xs text-muted-foreground">
            Valor leído: <span className="font-medium text-foreground">{extractedDisplay}</span>. Lo
            has cambiado.
          </p>
        ) : null}
      </PopoverContent>
    </Popover>
  );
}

function Tag({
  icon: Icon,
  className,
  children,
}: {
  icon: typeof ScanText;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", className)}>
      <Icon className="size-3.5" aria-hidden="true" />
      {children}
    </span>
  );
}
