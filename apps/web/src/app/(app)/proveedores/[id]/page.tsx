import { ArrowRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { z } from "zod";

import { DeleteSupplierButton } from "@/components/catalog/delete-supplier-button";
import { SupplierFormFields } from "@/components/catalog/supplier-form";
import { Skeleton } from "@/components/ui/skeleton";
import { getSupplier } from "@/lib/api/catalog";
import { ApiError } from "@/lib/api/client";
import { listCategories } from "@/lib/api/invoices";
import { formatDate, formatMoney } from "@/lib/format";

export const metadata: Metadata = { title: "Proveedor" };

export default function SupplierPage({ params }: PageProps<"/proveedores/[id]">) {
  return (
    <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
      <Supplier params={params} />
    </Suspense>
  );
}

async function Supplier({ params }: Pick<PageProps<"/proveedores/[id]">, "params">) {
  const { id } = await params;
  if (!z.uuid().safeParse(id).success) notFound();
  const [supplier, categories] = await Promise.all([
    getSupplier(id).catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 404) notFound();
      throw error;
    }),
    listCategories(),
  ]);

  return (
    <div className="grid grid-cols-1 gap-6">
      <div>
        <p className="text-sm text-muted-foreground">
          <Link href="/proveedores" className="underline-offset-4 hover:underline">
            Proveedores
          </Link>{" "}
          / Ficha
        </p>
        <h1 className="mt-1 truncate text-2xl font-semibold tracking-tight">{supplier.name}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{supplier.tax_id ?? "Sin NIF/CIF"}</p>
      </div>

      <section aria-labelledby="titulo-resumen" className="grid gap-3">
        <h2 id="titulo-resumen" className="sr-only">
          Resumen
        </h2>
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <li className="rounded-xl border bg-card p-4">
            <p className="text-sm text-muted-foreground">Facturas confirmadas</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">{supplier.validated_count}</p>
            {supplier.invoice_count > supplier.validated_count ? (
              <p className="text-xs text-muted-foreground">
                + {supplier.invoice_count - supplier.validated_count} sin confirmar
              </p>
            ) : null}
          </li>
          <li className="rounded-xl border bg-card p-4">
            <p className="text-sm text-muted-foreground">Total confirmado</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">
              {formatMoney(supplier.total_validated_eur)}
            </p>
            {supplier.has_other_currencies ? (
              <p className="text-xs text-muted-foreground">
                Solo euros: las facturas en otras monedas no se suman.
              </p>
            ) : null}
          </li>
          <li className="rounded-xl border bg-card p-4">
            <p className="text-sm text-muted-foreground">Última factura confirmada</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">
              {formatDate(supplier.last_issue_date)}
            </p>
          </li>
        </ul>
        {supplier.invoice_count > 0 ? (
          <Link
            href={`/facturas?proveedor=${supplier.id}`}
            className="inline-flex items-center gap-1 justify-self-start text-sm font-medium underline-offset-4 hover:underline"
          >
            Ver sus facturas
            <ArrowRight className="size-4" aria-hidden="true" />
          </Link>
        ) : null}
      </section>

      <section
        aria-labelledby="titulo-datos"
        className="grid gap-4 rounded-xl border bg-card p-4 sm:p-6"
      >
        <h2 id="titulo-datos" className="font-semibold">
          Datos del proveedor
        </h2>
        {!supplier.can_write ? (
          <p className="text-sm text-muted-foreground">
            Tu rol en este espacio de trabajo es de solo lectura.
          </p>
        ) : null}
        <SupplierFormFields
          key={supplier.updated_at}
          categories={categories}
          supplier={supplier}
          readOnly={!supplier.can_write}
        />
      </section>

      {supplier.can_write ? (
        <section
          aria-labelledby="titulo-eliminar"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-destructive/30 p-4 sm:p-6"
        >
          <div>
            <h2 id="titulo-eliminar" className="font-semibold">
              Eliminar proveedor
            </h2>
            <p className="text-sm text-muted-foreground">Sus facturas no se borran.</p>
          </div>
          <DeleteSupplierButton
            id={supplier.id}
            name={supplier.name}
            invoiceCount={supplier.invoice_count}
          />
        </section>
      ) : null}
    </div>
  );
}
