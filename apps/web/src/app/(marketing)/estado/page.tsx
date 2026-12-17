import type { Metadata } from "next";
import { Suspense } from "react";

import { fetchApiReadiness } from "@/lib/api/health";

export const metadata: Metadata = { title: "Estado del servicio" };

/** Estado real de los servicios, consultado en cada visita (sin caché). */
export default function StatusPage() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-12 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight">Estado del servicio</h1>
      <p className="mt-2 text-sm text-muted-foreground">
        Comprobación en tiempo real de los componentes de Finesba.
      </p>
      <section aria-labelledby="estado-servicios" className="mt-8">
        <h2 id="estado-servicios" className="sr-only">
          Estado de los servicios
        </h2>
        <Suspense fallback={<StatusSkeleton />}>
          <ServiceStatus />
        </Suspense>
      </section>
    </div>
  );
}

async function ServiceStatus() {
  const health = await fetchApiReadiness();
  if (!health.reachable) {
    return (
      <div role="status" className="rounded-lg border bg-card text-sm">
        <StatusRow name="API" status="error" detail="No responde" />
      </div>
    );
  }
  const { data } = health;
  return (
    <div role="status" className="divide-y rounded-lg border bg-card text-sm">
      <StatusRow name="API" status="ok" detail={`v${data.version}`} />
      {Object.entries(data.checks).map(([name, check]) => (
        <StatusRow key={name} name={name} status={check.status} />
      ))}
    </div>
  );
}

const STATUS_LABEL = { ok: "Operativo", error: "Incidencia", disabled: "Desactivado" } as const;
const STATUS_DOT = {
  ok: "bg-success",
  error: "bg-destructive",
  disabled: "bg-muted-foreground/50",
} as const;

function StatusRow({
  name,
  status,
  detail,
}: {
  name: string;
  status: keyof typeof STATUS_LABEL;
  detail?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-2 p-4">
      <div className="flex items-center gap-3">
        <span className={`size-2 rounded-full ${STATUS_DOT[status]}`} aria-hidden="true" />
        <span className="font-medium">{name}</span>
        {detail ? <span className="text-muted-foreground">{detail}</span> : null}
      </div>
      <span className="text-muted-foreground">{STATUS_LABEL[status]}</span>
    </div>
  );
}

function StatusSkeleton() {
  return (
    <div className="rounded-lg border bg-card" aria-busy="true">
      <span className="sr-only">Comprobando servicios…</span>
      {[0, 1].map((i) => (
        <div key={i} className="flex items-center gap-3 p-4">
          <div className="size-2 animate-pulse rounded-full bg-muted" />
          <div className="h-4 w-40 animate-pulse rounded bg-muted" />
        </div>
      ))}
    </div>
  );
}
