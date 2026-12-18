import {
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Image as ImageIcon,
} from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/app/empty-state";
import { AutoRefresh } from "@/components/documents/auto-refresh";
import { DeleteDocumentButton } from "@/components/documents/delete-document-button";
import { RetryDocumentButton } from "@/components/documents/retry-document-button";
import { StatusBadge } from "@/components/documents/status-badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { type InvoiceSummary, listDocuments } from "@/lib/api/documents";
import { formatBytes } from "@/lib/documents/rules";

export const PAGE_SIZE = 20;

// Zona horaria fija: el servidor y el navegador muestran la misma hora.
const dateFormat = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/Madrid",
});

function describe(mime: string, pages: number | null, size: number) {
  const kind = mime === "application/pdf" ? "PDF" : mime === "image/png" ? "PNG" : "JPG";
  const pageText =
    mime === "application/pdf" && pages ? ` · ${pages} ${pages === 1 ? "página" : "páginas"}` : "";
  return `${kind}${pageText} · ${formatBytes(size)}`;
}

function money(amount: string, currency: string) {
  // Intl acepta el decimal como texto: no pasa por coma flotante.
  return new Intl.NumberFormat("es-ES", { style: "currency", currency }).format(
    amount as Intl.StringNumericLiteral,
  );
}

function summaryText(summary: InvoiceSummary) {
  const parts = [
    summary.supplier_name,
    summary.invoice_number ? `Nº ${summary.invoice_number}` : null,
    summary.issue_date ? summary.issue_date.split("-").reverse().join("/") : null,
    summary.total ? money(summary.total, summary.currency) : null,
  ].filter(Boolean);
  return parts.length > 0 ? parts.join(" · ") : "No se han encontrado datos: revísalo a mano";
}

const IN_PROGRESS = new Set(["pending_processing", "processing"]);
const REVIEWABLE = new Set(["needs_review", "failed", "validated"]);

export async function UploadHistory({ page, canDelete }: { page: number; canDelete: boolean }) {
  const data = await listDocuments((page - 1) * PAGE_SIZE, PAGE_SIZE);

  if (data.total === 0) {
    return (
      <EmptyState
        icon={FileUp}
        headingLevel={3}
        title="Aún no has subido documentos"
        description="Los archivos que subas aparecerán aquí con su estado."
      />
    );
  }

  const first = data.offset + 1;
  const last = data.offset + data.items.length;
  const pages = Math.ceil(data.total / PAGE_SIZE);
  const inProgress = data.items.some((doc) => doc.status && IN_PROGRESS.has(doc.status));

  return (
    <div className="grid grid-cols-1 gap-3">
      <AutoRefresh active={inProgress} />
      <div className="rounded-xl border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Documento</TableHead>
              <TableHead className="hidden sm:table-cell">Subido</TableHead>
              <TableHead className="hidden sm:table-cell">Estado</TableHead>
              <TableHead className="pr-4 text-right">
                <span className="sr-only">Acciones</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.items.map((doc) => {
              const Icon = doc.mime_type === "application/pdf" ? FileText : ImageIcon;
              return (
                <TableRow key={doc.id}>
                  <TableCell className="w-full max-w-0 pl-4 sm:w-1/2 sm:min-w-56">
                    <div className="flex items-center gap-3">
                      <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden="true" />
                      <div className="min-w-0">
                        <p className="truncate font-medium" title={doc.original_filename}>
                          {doc.original_filename}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {describe(doc.mime_type, doc.page_count, doc.size_bytes)}
                        </p>
                        {doc.summary ? (
                          <p
                            className="mt-1 truncate text-xs text-foreground/80"
                            title={summaryText(doc.summary)}
                          >
                            {summaryText(doc.summary)}
                          </p>
                        ) : null}
                        {doc.status === "failed" && doc.error_message ? (
                          <p className="mt-1 text-xs whitespace-normal text-destructive">
                            {doc.error_message}
                          </p>
                        ) : null}
                        {/* En móvil, fecha y estado van bajo el nombre en lugar de en columnas. */}
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 sm:hidden">
                          <StatusBadge status={doc.status} />
                          <time dateTime={doc.created_at} className="text-xs text-muted-foreground">
                            {dateFormat.format(new Date(doc.created_at))}
                          </time>
                        </div>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell className="hidden whitespace-nowrap text-muted-foreground sm:table-cell">
                    <time dateTime={doc.created_at}>
                      {dateFormat.format(new Date(doc.created_at))}
                    </time>
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">
                    <StatusBadge status={doc.status} />
                  </TableCell>
                  <TableCell className="pr-4">
                    <div className="flex items-center justify-end gap-0.5">
                      {doc.invoice_id && doc.status && REVIEWABLE.has(doc.status) ? (
                        <Button
                          asChild
                          size="sm"
                          variant={doc.status === "validated" ? "ghost" : "outline"}
                          className="mr-1"
                        >
                          <Link
                            href={`/facturas/${doc.invoice_id}/revisar`}
                            aria-label={`${doc.status === "validated" ? "Ver" : "Revisar"} ${doc.original_filename}`}
                          >
                            {doc.status === "validated" ? "Ver" : "Revisar"}
                          </Link>
                        </Button>
                      ) : null}
                      {canDelete && doc.status === "failed" ? (
                        <RetryDocumentButton id={doc.id} filename={doc.original_filename} />
                      ) : null}
                      <Button
                        asChild
                        variant="ghost"
                        size="icon"
                        className="size-8 text-muted-foreground"
                      >
                        <a
                          href={`/api/documentos/${doc.id}/archivo`}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-label={`Abrir ${doc.original_filename} en una pestaña nueva`}
                        >
                          <ExternalLink aria-hidden="true" />
                        </a>
                      </Button>
                      <Button
                        asChild
                        variant="ghost"
                        size="icon"
                        className="size-8 text-muted-foreground"
                      >
                        <a
                          href={`/api/documentos/${doc.id}/archivo?descargar=1`}
                          aria-label={`Descargar ${doc.original_filename}`}
                        >
                          <Download aria-hidden="true" />
                        </a>
                      </Button>
                      {canDelete && doc.status !== "validated" ? (
                        <DeleteDocumentButton id={doc.id} filename={doc.original_filename} />
                      ) : null}
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
      <nav
        aria-label="Paginación del historial"
        className="flex items-center justify-between gap-2 text-sm"
      >
        <p className="text-muted-foreground">
          {first}–{last} de {data.total}
        </p>
        {pages > 1 ? (
          <div className="flex gap-2">
            <PageLink page={page - 1} disabled={page <= 1} label="Anterior">
              <ChevronLeft aria-hidden="true" />
              Anterior
            </PageLink>
            <PageLink page={page + 1} disabled={page >= pages} label="Siguiente">
              Siguiente
              <ChevronRight aria-hidden="true" />
            </PageLink>
          </div>
        ) : null}
      </nav>
    </div>
  );
}

function PageLink({
  page,
  disabled,
  label,
  children,
}: {
  page: number;
  disabled: boolean;
  label: string;
  children: React.ReactNode;
}) {
  if (disabled) {
    return (
      <Button variant="outline" size="sm" disabled aria-label={`${label} (no disponible)`}>
        {children}
      </Button>
    );
  }
  return (
    <Button asChild variant="outline" size="sm">
      <Link href={page === 1 ? "/facturas/subir" : `/facturas/subir?pagina=${page}`} scroll={false}>
        {children}
      </Link>
    </Button>
  );
}
