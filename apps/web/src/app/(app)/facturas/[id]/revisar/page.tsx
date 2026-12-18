import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { z } from "zod";

import { InvoiceHistory } from "@/components/invoices/invoice-history";
import { ReviewScreen } from "@/components/invoices/review-screen";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";
import { getInvoice, listCategories } from "@/lib/api/invoices";

export const metadata: Metadata = { title: "Revisar factura" };

export default function ReviewPage({ params }: PageProps<"/facturas/[id]/revisar">) {
  return (
    <Suspense fallback={<ReviewSkeleton />}>
      <Review params={params} />
    </Suspense>
  );
}

async function Review({ params }: Pick<PageProps<"/facturas/[id]/revisar">, "params">) {
  const { id } = await params;
  if (!z.uuid().safeParse(id).success) notFound();
  const [invoice, categories] = await Promise.all([
    getInvoice(id).catch((error: unknown) => {
      if (error instanceof ApiError && error.status === 404) notFound();
      throw error;
    }),
    listCategories(),
  ]);
  // `key`: al pasar a la siguiente factura, el formulario empieza de cero.
  return (
    <ReviewScreen
      key={invoice.id}
      initial={invoice}
      categories={categories}
      history={
        <Suspense fallback={<Skeleton className="h-40" />}>
          <InvoiceHistory id={invoice.id} />
        </Suspense>
      }
    />
  );
}

function ReviewSkeleton() {
  return (
    <div data-layout="wide" className="grid gap-6" aria-busy="true">
      <span className="sr-only">Cargando la factura…</span>
      <Skeleton className="h-16 w-80" />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
        <Skeleton className="hidden h-[70svh] lg:block" />
        <div className="grid gap-4">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-36" />
          ))}
        </div>
      </div>
    </div>
  );
}
