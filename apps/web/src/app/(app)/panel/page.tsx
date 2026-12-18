import { ArrowRight, CircleAlert, CircleCheck, Clock, Eye, FileText, Upload } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { EmptyState } from "@/components/app/empty-state";
import { PageHeader } from "@/components/app/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getInvoiceCounts } from "@/lib/api/invoices";
import { getMe } from "@/lib/api/me";

export const metadata: Metadata = { title: "Panel" };

export default function PanelPage() {
  return (
    <div className="grid gap-8">
      <Suspense fallback={<Skeleton className="h-14 w-72" />}>
        <Greeting />
      </Suspense>
      <Suspense fallback={<Skeleton className="h-40 w-full rounded-xl" />}>
        <Overview />
      </Suspense>
    </div>
  );
}

async function Greeting() {
  const me = await getMe();
  const firstName = me.profile.full_name?.split(" ")[0];
  return (
    <PageHeader
      title={firstName ? `Hola, ${firstName}` : "Hola"}
      description="Resumen de tu actividad."
    />
  );
}

async function Overview() {
  const counts = await getInvoiceCounts();
  const inQueue = counts.pending_processing + counts.processing;
  const total = inQueue + counts.failed + counts.needs_review + counts.validated;

  if (total === 0) {
    return (
      <EmptyState
        icon={FileText}
        title="Todavía no has subido facturas"
        description="Sube tus facturas: Finesba leerá sus datos y podrás revisarlos y confirmarlos. Las facturas confirmadas alimentarán este panel."
        action={
          <Button asChild>
            <Link href="/facturas/subir">
              <Upload aria-hidden="true" />
              Subir facturas
            </Link>
          </Button>
        }
      />
    );
  }

  const tiles = [
    {
      label: "Pendientes de revisión",
      value: counts.needs_review,
      icon: Eye,
      href: "/facturas?estado=needs_review",
    },
    {
      label: "Confirmadas",
      value: counts.validated,
      icon: CircleCheck,
      href: "/facturas?estado=validated",
    },
    // Dos estados a la vez: el historial de subidas los muestra juntos.
    { label: "En cola o procesando", value: inQueue, icon: Clock, href: "/facturas/subir" },
    {
      label: "No se pudieron leer",
      value: counts.failed,
      icon: CircleAlert,
      href: "/facturas?estado=failed",
    },
  ];

  return (
    <div className="grid gap-6">
      {counts.next_review_id ? (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-5">
          <div>
            <p className="font-medium">
              {counts.needs_review === 1
                ? "Tienes 1 factura pendiente de revisión"
                : `Tienes ${counts.needs_review} facturas pendientes de revisión`}
            </p>
            <p className="mt-1 text-sm text-muted-foreground">
              Compara los datos leídos con el documento y confírmalos para que cuenten.
            </p>
          </div>
          <Button asChild>
            <Link href={`/facturas/${counts.next_review_id}/revisar`}>
              Empezar a revisar
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        </div>
      ) : null}
      <section aria-labelledby="titulo-estado" className="grid gap-3">
        <h2 id="titulo-estado" className="text-lg font-semibold tracking-tight">
          Estado de tus facturas
        </h2>
        <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {tiles.map(({ label, value, icon: Icon, href }) => (
            <li key={label}>
              <Link
                href={href}
                className="block h-full rounded-xl border bg-card p-4 transition-colors hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                <span className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Icon className="size-4" aria-hidden="true" />
                  {label}
                </span>
                <span className="mt-2 block text-2xl font-semibold tabular-nums">{value}</span>
              </Link>
            </li>
          ))}
        </ul>
        <p className="text-sm text-muted-foreground">
          Los gráficos de gastos, IVA soportado y vencimientos llegarán en una próxima versión.{" "}
          <Link
            href="/facturas"
            className="font-medium text-foreground underline-offset-4 hover:underline"
          >
            Ver todas las facturas
          </Link>
        </p>
      </section>
    </div>
  );
}
