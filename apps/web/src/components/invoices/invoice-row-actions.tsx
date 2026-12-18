"use client";

import { Download, Eye, FileSearch, MoreHorizontal, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState, useTransition } from "react";
import { toast } from "sonner";

import { deleteDocumentAction } from "@/app/(app)/facturas/subir/actions";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { InvoiceListItem } from "@/lib/api/invoices";

/**
 * Acciones de una fila: revisar, abrir o descargar el original y eliminar.
 * Una factura confirmada no se puede eliminar (hay que reabrirla antes), igual
 * que en el historial de subidas: el API lo impide con un 409.
 */
export function InvoiceRowActions({
  item,
  name,
  canWrite,
}: {
  item: InvoiceListItem;
  name: string;
  canWrite: boolean;
}) {
  const [confirming, setConfirming] = useState(false);
  const [pending, startTransition] = useTransition();
  const documentId = item.document_id;
  const canDelete = canWrite && documentId !== null && item.status !== "validated";

  function remove() {
    if (!documentId) return;
    startTransition(async () => {
      const result = await deleteDocumentAction(documentId);
      if (result.ok) toast.success("Factura eliminada.");
      else toast.error(result.message);
    });
  }

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            variant="ghost"
            size="icon"
            className="size-8 text-muted-foreground"
            aria-label={`Acciones de ${name}`}
            disabled={pending}
          >
            <MoreHorizontal aria-hidden="true" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-52">
          <DropdownMenuItem asChild>
            <Link href={`/facturas/${item.id}/revisar`}>
              <FileSearch aria-hidden="true" />
              {item.status === "validated" ? "Ver datos" : "Revisar"}
            </Link>
          </DropdownMenuItem>
          {documentId ? (
            <>
              <DropdownMenuItem asChild>
                <a href={`/api/documentos/${documentId}/archivo`} target="_blank" rel="noreferrer">
                  <Eye aria-hidden="true" />
                  Abrir el original
                </a>
              </DropdownMenuItem>
              <DropdownMenuItem asChild>
                <a href={`/api/documentos/${documentId}/archivo?descargar=1`}>
                  <Download aria-hidden="true" />
                  Descargar el original
                </a>
              </DropdownMenuItem>
            </>
          ) : null}
          {canDelete ? (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => setConfirming(true)}>
                <Trash2 aria-hidden="true" />
                Eliminar
              </DropdownMenuItem>
            </>
          ) : null}
        </DropdownMenuContent>
      </DropdownMenu>
      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>¿Eliminar esta factura?</AlertDialogTitle>
            <AlertDialogDescription>
              Se borrarán «{item.document_filename ?? name}» y los datos leídos. Esta acción no se
              puede deshacer.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancelar</AlertDialogCancel>
            <AlertDialogAction variant="destructive" onClick={remove}>
              Eliminar
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </>
  );
}
