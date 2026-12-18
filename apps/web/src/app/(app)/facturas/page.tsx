import { ChevronLeft, ChevronRight, FileText, SearchX, Upload } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { EmptyState } from "@/components/app/empty-state";
import { PageHeader } from "@/components/app/page-header";
import { InvoiceFilters } from "@/components/invoices/invoice-filters";
import { InvoiceTable } from "@/components/invoices/invoice-table";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getSupplier } from "@/lib/api/catalog";
import { ApiError } from "@/lib/api/client";
import { listCategories, listInvoices, listTags } from "@/lib/api/invoices";
import { canWriteActiveOrg } from "@/lib/api/me";
import { todayInSpain } from "@/lib/dates";
import {
  activeFilterCount,
  type ListState,
  listHref,
  PAGE_SIZE,
  parseListState,
  toApiQuery,
} from "@/lib/invoices/query";

export const metadata: Metadata = { title: "Facturas" };

export default function InvoicesPage({ searchParams }: PageProps<"/facturas">) {
  return (
    <div className="grid grid-cols-1 gap-6">
      <PageHeader
        title="Facturas"
        description="Todas tus facturas: busca, filtra y organízalas."
        actions={
          <Button asChild>
            <Link href="/facturas/subir">
              <Upload aria-hidden="true" />
              Subir facturas
            </Link>
          </Button>
        }
      />
      <Suspense fallback={<ListSkeleton />}>
        <InvoiceList searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function InvoiceList({ searchParams }: Pick<PageProps<"/facturas">, "searchParams">) {
  const state = parseListState(await searchParams);
  const [result, categories, tags, canWrite, supplierName] = await Promise.all([
    listInvoices(toApiQuery(state)).catch((error: unknown) => {
      // Un importe mal escrito en los filtros («1,234») no debe romper la página.
      if (error instanceof ApiError && error.status === 422) return null;
      throw error;
    }),
    listCategories(),
    listTags(),
    canWriteActiveOrg(),
    state.proveedor
      ? getSupplier(state.proveedor)
          .then((s) => s.name)
          .catch(() => null)
      : Promise.resolve(null),
  ]);

  const filters = (
    <InvoiceFilters state={state} categories={categories} tags={tags} supplierName={supplierName} />
  );

  if (result === null) {
    return (
      <>
        {filters}
        <p
          role="alert"
          className="rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
        >
          Revisa los importes de «Más filtros»: escribe los decimales con coma, por ejemplo
          1.234,56.
        </p>
      </>
    );
  }

  if (result.total === 0) {
    const filtered = activeFilterCount(state) > 0;
    return (
      <>
        {filtered ? filters : null}
        {filtered ? (
          <EmptyState
            icon={SearchX}
            title="Ninguna factura coincide con los filtros"
            description="Prueba con otra búsqueda o quita algún filtro."
            action={
              <Button asChild variant="outline">
                <Link href="/facturas">Limpiar filtros</Link>
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={FileText}
            title="Todavía no tienes facturas"
            description="Sube tus facturas en PDF o en foto: Finesba leerá sus datos para que los revises."
            action={
              <Button asChild>
                <Link href="/facturas/subir">
                  <Upload aria-hidden="true" />
                  Subir facturas
                </Link>
              </Button>
            }
          />
        )}
      </>
    );
  }

  return (
    <>
      {filters}
      <InvoiceTable
        items={result.items}
        canWrite={canWrite}
        categories={categories}
        today={todayInSpain()}
      />
      <Pagination state={state} total={result.total} shown={result.items.length} />
    </>
  );
}

function Pagination({ state, total, shown }: { state: ListState; total: number; shown: number }) {
  const first = (state.pagina - 1) * PAGE_SIZE + 1;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  return (
    <nav
      aria-label="Paginación de facturas"
      className="flex items-center justify-between gap-2 text-sm"
    >
      <p className="text-muted-foreground">
        {shown > 0 ? `${first}–${first + shown - 1} de ${total}` : `0 de ${total}`}
      </p>
      {pages > 1 ? (
        <div className="flex items-center gap-2">
          <span className="text-muted-foreground">
            Página {state.pagina} de {pages}
          </span>
          <PageLink state={state} page={state.pagina - 1} disabled={state.pagina <= 1}>
            <ChevronLeft aria-hidden="true" />
            Anterior
          </PageLink>
          <PageLink state={state} page={state.pagina + 1} disabled={state.pagina >= pages}>
            Siguiente
            <ChevronRight aria-hidden="true" />
          </PageLink>
        </div>
      ) : null}
    </nav>
  );
}

function PageLink({
  state,
  page,
  disabled,
  children,
}: {
  state: ListState;
  page: number;
  disabled: boolean;
  children: React.ReactNode;
}) {
  if (disabled) {
    return (
      <Button variant="outline" size="sm" disabled>
        {children}
      </Button>
    );
  }
  return (
    <Button asChild variant="outline" size="sm">
      <Link href={listHref(state, { pagina: page })} scroll={false}>
        {children}
      </Link>
    </Button>
  );
}

function ListSkeleton() {
  return (
    <div className="grid gap-3" aria-busy="true">
      <span className="sr-only">Cargando las facturas…</span>
      <Skeleton className="h-9 w-full" />
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}
