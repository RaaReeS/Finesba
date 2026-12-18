import { Building2, ChevronLeft, ChevronRight, SearchX } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { EmptyState } from "@/components/app/empty-state";
import { PageHeader } from "@/components/app/page-header";
import { NewSupplierButton } from "@/components/catalog/new-supplier-button";
import { SupplierSearch } from "@/components/catalog/supplier-search";
import { CategoryDot } from "@/components/invoices/payment-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { listSuppliers } from "@/lib/api/catalog";
import { listCategories } from "@/lib/api/invoices";
import { SUPPLIER_SORTS, type SupplierSortValue, supplierHref } from "@/lib/catalog/query";
import { canWriteActiveOrg } from "@/lib/api/me";
import { formatDate, formatMoney } from "@/lib/format";

export const metadata: Metadata = { title: "Proveedores" };

const PAGE_SIZE = 25;

export default function SuppliersPage({ searchParams }: PageProps<"/proveedores">) {
  return (
    <div className="grid grid-cols-1 gap-6">
      <Suspense fallback={<Skeleton className="h-14 w-full" />}>
        <Header />
      </Suspense>
      <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
        <SupplierList searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function Header() {
  const [canWrite, categories] = await Promise.all([canWriteActiveOrg(), listCategories()]);
  return (
    <PageHeader
      title="Proveedores"
      description="Se crean al confirmar facturas. Los importes solo cuentan facturas confirmadas."
      actions={canWrite ? <NewSupplierButton categories={categories} /> : undefined}
    />
  );
}

function one(value: string | string[] | undefined) {
  return (Array.isArray(value) ? value[0] : value)?.trim() ?? "";
}

async function SupplierList({ searchParams }: Pick<PageProps<"/proveedores">, "searchParams">) {
  const params = await searchParams;
  const q = one(params.q).slice(0, 100);
  const ordenRaw = one(params.orden);
  const orden: SupplierSortValue = SUPPLIER_SORTS.some((s) => s.value === ordenRaw)
    ? (ordenRaw as SupplierSortValue)
    : "nombre";
  const page = Math.min(4000, Math.max(1, Number.parseInt(one(params.pagina), 10) || 1));
  const sort = SUPPLIER_SORTS.find((s) => s.value === orden) ?? SUPPLIER_SORTS[0];
  const data = await listSuppliers({
    q: q || undefined,
    sort: sort.sort,
    order: sort.order,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  });

  if (data.total === 0 && !q) {
    return (
      <EmptyState
        icon={Building2}
        title="Todavía no tienes proveedores"
        description="Aparecerán aquí al confirmar tus primeras facturas. También puedes darlos de alta a mano."
        action={
          <Button asChild variant="outline">
            <Link href="/facturas?estado=needs_review">Revisar facturas pendientes</Link>
          </Button>
        }
      />
    );
  }

  const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
  const first = data.offset + 1;
  return (
    <>
      <SupplierSearch q={q} orden={orden} />
      {data.total === 0 ? (
        <EmptyState
          icon={SearchX}
          title="Ningún proveedor coincide con la búsqueda"
          description="Prueba con otro nombre o NIF."
        />
      ) : (
        <div className="rounded-xl border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Proveedor</TableHead>
                <TableHead className="hidden md:table-cell">Categoría por defecto</TableHead>
                <TableHead className="hidden text-right sm:table-cell">Confirmadas</TableHead>
                <TableHead className="hidden lg:table-cell">Última factura</TableHead>
                <TableHead className="pr-4 text-right">Total confirmado</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.items.map((s) => (
                <TableRow key={s.id}>
                  <TableCell className="w-full max-w-0 pl-4 sm:min-w-56">
                    <Link
                      href={`/proveedores/${s.id}`}
                      className="block truncate font-medium underline-offset-4 hover:underline"
                      title={s.name}
                    >
                      {s.name}
                    </Link>
                    <p className="truncate text-xs text-muted-foreground">
                      {s.tax_id ?? "Sin NIF"}
                      {s.iban_last4 ? ` · IBAN ···${s.iban_last4}` : ""}
                      <span className="sm:hidden"> · {s.validated_count} confirmadas</span>
                    </p>
                  </TableCell>
                  <TableCell className="hidden md:table-cell">
                    {s.default_category ? (
                      <span className="inline-flex items-center gap-1.5">
                        <CategoryDot color={s.default_category.color} />
                        {s.default_category.name}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="hidden text-right tabular-nums sm:table-cell">
                    {s.validated_count}
                  </TableCell>
                  <TableCell className="hidden tabular-nums lg:table-cell">
                    {formatDate(s.last_issue_date)}
                  </TableCell>
                  <TableCell className="pr-4 text-right font-medium tabular-nums">
                    {formatMoney(s.total_validated_eur)}
                    {s.has_other_currencies ? (
                      <span className="block text-xs font-normal text-muted-foreground">
                        + otras monedas
                      </span>
                    ) : null}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
      {data.total > 0 ? (
        <nav
          aria-label="Paginación de proveedores"
          className="flex items-center justify-between gap-2 text-sm"
        >
          <p className="text-muted-foreground">
            {first}–{data.offset + data.items.length} de {data.total}
          </p>
          {pages > 1 ? (
            <div className="flex gap-2">
              <Button asChild={page > 1} variant="outline" size="sm" disabled={page <= 1}>
                {page > 1 ? (
                  <Link href={supplierHref(q, orden, page - 1)}>
                    <ChevronLeft aria-hidden="true" />
                    Anterior
                  </Link>
                ) : (
                  <span>
                    <ChevronLeft aria-hidden="true" />
                    Anterior
                  </span>
                )}
              </Button>
              <Button asChild={page < pages} variant="outline" size="sm" disabled={page >= pages}>
                {page < pages ? (
                  <Link href={supplierHref(q, orden, page + 1)}>
                    Siguiente
                    <ChevronRight aria-hidden="true" />
                  </Link>
                ) : (
                  <span>
                    Siguiente
                    <ChevronRight aria-hidden="true" />
                  </span>
                )}
              </Button>
            </div>
          ) : null}
        </nav>
      ) : null}
    </>
  );
}
