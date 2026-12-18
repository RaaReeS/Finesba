"use client";

import { CircleAlert, CreditCard, Download, FolderInput, LoaderCircle, Tag, X } from "lucide-react";
import Link from "next/link";
import { useState, useTransition } from "react";
import { toast } from "sonner";

import { bulkInvoicesAction } from "@/app/(app)/facturas/actions";
import { StatusBadge } from "@/components/documents/status-badge";
import { InvoiceRowActions } from "@/components/invoices/invoice-row-actions";
import { CategoryDot, PaymentBadge } from "@/components/invoices/payment-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { BulkAction, InvoiceListItem } from "@/lib/api/invoices";
import { EXPORT_FORMATS, selectionExportHref } from "@/lib/exports/query";
import { formatDate, formatMoney } from "@/lib/format";

type Props = {
  items: InvoiceListItem[];
  canWrite: boolean;
  categories: { id: string; name: string; color: string | null }[];
  today: string;
};

function title(item: InvoiceListItem) {
  return item.supplier_name ?? item.document_filename ?? "Factura sin proveedor";
}

export function InvoiceTable({ items, canWrite, categories, today }: Props) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  // Si cambian las filas (otra página, otros filtros), se olvida la selección que ya no se ve.
  const [shownIds, setShownIds] = useState(() => items.map((i) => i.id).join());
  const currentIds = items.map((i) => i.id).join();
  if (currentIds !== shownIds) {
    setShownIds(currentIds);
    setSelected((prev) => new Set([...prev].filter((id) => items.some((i) => i.id === id))));
  }

  const allSelected = items.length > 0 && selected.size === items.length;
  const someSelected = selected.size > 0 && !allSelected;

  function toggle(id: string, checked: boolean) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });
  }

  return (
    <div className="grid gap-3">
      {canWrite && selected.size > 0 ? (
        <BulkBar
          ids={[...selected]}
          categories={categories}
          today={today}
          onDone={() => setSelected(new Set())}
        />
      ) : null}
      <div className="rounded-xl border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              {canWrite ? (
                <TableHead className="w-10 pl-4">
                  <Checkbox
                    checked={allSelected ? true : someSelected ? "indeterminate" : false}
                    onCheckedChange={(v) =>
                      setSelected(v === true ? new Set(items.map((i) => i.id)) : new Set())
                    }
                    aria-label="Seleccionar todas las facturas de esta página"
                  />
                </TableHead>
              ) : null}
              <TableHead className={canWrite ? undefined : "pl-4"}>Factura</TableHead>
              <TableHead className="hidden md:table-cell">Emisión</TableHead>
              <TableHead className="hidden lg:table-cell">Categoría</TableHead>
              <TableHead className="hidden sm:table-cell">Estado</TableHead>
              <TableHead className="hidden md:table-cell">Pago</TableHead>
              <TableHead className="text-right">Total</TableHead>
              <TableHead className="w-12 pr-2">
                <span className="sr-only">Acciones</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((item) => {
              const name = title(item);
              return (
                <TableRow key={item.id} data-state={selected.has(item.id) ? "selected" : undefined}>
                  {canWrite ? (
                    <TableCell className="pl-4">
                      <Checkbox
                        checked={selected.has(item.id)}
                        onCheckedChange={(v) => toggle(item.id, v === true)}
                        aria-label={`Seleccionar ${name}`}
                      />
                    </TableCell>
                  ) : null}
                  <TableCell className={`w-full max-w-0 sm:min-w-56 ${canWrite ? "" : "pl-4"}`}>
                    <Link
                      href={`/facturas/${item.id}/revisar`}
                      className="block truncate font-medium underline-offset-4 hover:underline"
                      title={name}
                    >
                      {name}
                    </Link>
                    <p className="truncate text-xs text-muted-foreground">
                      {item.invoice_number ? `Nº ${item.invoice_number}` : "Sin número"}
                      {item.issue_date ? (
                        <span className="md:hidden"> · {formatDate(item.issue_date)}</span>
                      ) : null}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-1 empty:hidden">
                      <span className="sm:hidden">
                        <StatusBadge status={item.status} />
                      </span>
                      {item.open_alerts > 0 ? (
                        <span className="inline-flex items-center gap-1 text-xs text-warning">
                          <CircleAlert className="size-3.5" aria-hidden="true" />
                          {item.open_alerts === 1
                            ? "1 incidencia"
                            : `${item.open_alerts} incidencias`}
                        </span>
                      ) : null}
                      {item.tags.map((t) => (
                        <span
                          key={t}
                          className="rounded-full border px-1.5 py-px text-[11px] text-muted-foreground"
                        >
                          {t}
                        </span>
                      ))}
                    </div>
                  </TableCell>
                  <TableCell className="hidden tabular-nums md:table-cell">
                    {formatDate(item.issue_date)}
                  </TableCell>
                  <TableCell className="hidden lg:table-cell">
                    {item.category ? (
                      <span className="inline-flex items-center gap-1.5">
                        <CategoryDot color={item.category.color} />
                        {item.category.name}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="hidden sm:table-cell">
                    <StatusBadge status={item.status} />
                  </TableCell>
                  <TableCell className="hidden md:table-cell">
                    {item.status === "validated" ? (
                      <div className="grid gap-0.5">
                        <PaymentBadge status={item.payment_status} />
                        {item.payment_status !== "paid" && item.due_date ? (
                          <span className="text-xs text-muted-foreground">
                            vence {formatDate(item.due_date)}
                          </span>
                        ) : null}
                      </div>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right font-medium tabular-nums">
                    {formatMoney(item.total, item.currency)}
                  </TableCell>
                  <TableCell className="pr-2">
                    <InvoiceRowActions item={item} name={name} canWrite={canWrite} />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Acciones en lote
// ---------------------------------------------------------------------------
const NONE = "__ninguna__";

function BulkBar({
  ids,
  categories,
  today,
  onDone,
}: {
  ids: string[];
  categories: Props["categories"];
  today: string;
  onDone: () => void;
}) {
  const [pending, startTransition] = useTransition();
  const [category, setCategory] = useState<string>(NONE);
  const [tag, setTag] = useState("");
  const [paidAt, setPaidAt] = useState(today);
  const [open, setOpen] = useState<"category" | "tag" | "payment" | null>(null);

  function run(
    action: BulkAction,
    extra: { category_id?: string | null; tag?: string; paid_at?: string },
  ) {
    startTransition(async () => {
      const result = await bulkInvoicesAction({ ids, action, ...extra });
      if (!result.ok) {
        toast.error(result.message);
        return;
      }
      setOpen(null);
      const done =
        result.updated === 1
          ? "1 factura actualizada."
          : `${result.updated} facturas actualizadas.`;
      if (result.skipped > 0) {
        const reason =
          action === "mark_paid" || action === "mark_pending"
            ? "solo se registra el pago de facturas confirmadas"
            : "no admitían el cambio";
        toast.warning(`${done} ${result.skipped} sin cambiar: ${reason}.`);
      } else {
        toast.success(done);
      }
      onDone();
    });
  }

  return (
    <div
      role="region"
      aria-label="Acciones con las facturas seleccionadas"
      className="flex flex-wrap items-center gap-2 rounded-xl border border-primary/30 bg-primary/5 px-3 py-2"
    >
      <p className="mr-1 text-sm font-medium" aria-live="polite">
        {ids.length === 1 ? "1 seleccionada" : `${ids.length} seleccionadas`}
      </p>

      <Popover open={open === "category"} onOpenChange={(o) => setOpen(o ? "category" : null)}>
        <PopoverTrigger asChild>
          <Button size="sm" variant="outline" disabled={pending}>
            <FolderInput aria-hidden="true" />
            Categoría
          </Button>
        </PopoverTrigger>
        <PopoverContent align="start" className="grid w-72 gap-3">
          <Label htmlFor="lote-categoria">Poner la categoría</Label>
          <Select value={category} onValueChange={setCategory}>
            <SelectTrigger id="lote-categoria" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NONE}>Sin categoría</SelectItem>
              {categories.map((c) => (
                <SelectItem key={c.id} value={c.id}>
                  <CategoryDot color={c.color} />
                  {c.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Button
            size="sm"
            disabled={pending}
            onClick={() =>
              run("set_category", { category_id: category === NONE ? null : category })
            }
          >
            Aplicar a {ids.length}
          </Button>
        </PopoverContent>
      </Popover>

      <Popover open={open === "tag"} onOpenChange={(o) => setOpen(o ? "tag" : null)}>
        <PopoverTrigger asChild>
          <Button size="sm" variant="outline" disabled={pending}>
            <Tag aria-hidden="true" />
            Etiqueta
          </Button>
        </PopoverTrigger>
        <PopoverContent align="start" className="grid w-72 gap-3">
          <Label htmlFor="lote-etiqueta">Etiqueta</Label>
          <Input
            id="lote-etiqueta"
            value={tag}
            onChange={(e) => setTag(e.target.value)}
            maxLength={30}
            autoComplete="off"
          />
          <div className="grid grid-cols-2 gap-2">
            <Button
              size="sm"
              disabled={pending || !tag.trim()}
              onClick={() => run("add_tag", { tag: tag.trim() })}
            >
              Añadir
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={pending || !tag.trim()}
              onClick={() => run("remove_tag", { tag: tag.trim() })}
            >
              Quitar
            </Button>
          </div>
        </PopoverContent>
      </Popover>

      <Popover open={open === "payment"} onOpenChange={(o) => setOpen(o ? "payment" : null)}>
        <PopoverTrigger asChild>
          <Button size="sm" variant="outline" disabled={pending}>
            <CreditCard aria-hidden="true" />
            Pago
          </Button>
        </PopoverTrigger>
        <PopoverContent align="start" className="grid w-72 gap-3">
          <p className="text-xs text-muted-foreground">Solo se registra en facturas confirmadas.</p>
          <div className="grid gap-1.5">
            <Label htmlFor="lote-fecha-pago">Fecha de pago</Label>
            <Input
              id="lote-fecha-pago"
              type="date"
              max={today}
              value={paidAt}
              onChange={(e) => setPaidAt(e.target.value)}
            />
          </div>
          <Button
            size="sm"
            disabled={pending || !paidAt}
            onClick={() => run("mark_paid", { paid_at: paidAt })}
          >
            Marcar como pagadas
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={pending}
            onClick={() => run("mark_pending", {})}
          >
            Marcar como pendientes
          </Button>
        </PopoverContent>
      </Popover>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button size="sm" variant="outline" disabled={pending}>
            <Download aria-hidden="true" />
            Exportar
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          {EXPORT_FORMATS.map((f) => (
            <DropdownMenuItem key={f.value} asChild>
              {/* Enlace normal: el navegador descarga el archivo sin salir de la página. */}
              <a href={selectionExportHref(f.value, ids)} download>
                {f.label}
              </a>
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>

      <div className="ml-auto flex items-center gap-1">
        {pending ? (
          <LoaderCircle className="size-4 animate-spin text-muted-foreground" aria-hidden="true" />
        ) : null}
        <Button size="sm" variant="ghost" onClick={onDone} disabled={pending}>
          <X aria-hidden="true" />
          Deseleccionar
        </Button>
      </div>
    </div>
  );
}
