"use client";

import { RotateCw } from "lucide-react";
import { useTransition } from "react";
import { toast } from "sonner";

import { reprocessDocumentAction } from "@/app/(app)/facturas/subir/actions";
import { Button } from "@/components/ui/button";

export function RetryDocumentButton({ id, filename }: { id: string; filename: string }) {
  const [pending, startTransition] = useTransition();

  function retry() {
    startTransition(async () => {
      const result = await reprocessDocumentAction(id);
      if (result.ok) toast.success("Documento en cola de nuevo.");
      else toast.error(result.message);
    });
  }

  return (
    <Button
      variant="ghost"
      size="icon"
      className="size-8 text-muted-foreground"
      onClick={retry}
      disabled={pending}
      aria-label={`Volver a procesar ${filename}`}
      title="Volver a procesar"
    >
      <RotateCw className={pending ? "animate-spin" : undefined} aria-hidden="true" />
    </Button>
  );
}
