import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/brand/logo";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { fetchApiReadiness } from "@/lib/api/health";

/**
 * Página provisional de la Fase 1: verifica que frontend y backend se comunican.
 * Se sustituirá por la landing pública en la Fase 3.
 */
export default function Home() {
  return (
    <div className="flex flex-1 flex-col">
      <header className="border-b">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between px-6">
          <Logo />
          <nav aria-label="Cuenta" className="flex items-center gap-2">
            <ThemeToggle />
            <Button asChild variant="ghost" size="sm">
              <Link href="/iniciar-sesion">Iniciar sesión</Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/registro">Crear cuenta</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-16">
        <p className="text-sm font-medium text-primary">Fase 1 · Entorno de desarrollo</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
          Convierte tus facturas en información útil, automáticamente.
        </h1>
        <p className="mt-4 max-w-2xl text-muted-foreground">
          Esta página comprueba el estado real de los servicios. La landing, la autenticación y el
          panel de control se construyen en las siguientes fases.
        </p>

        <section aria-labelledby="estado-servicios" className="mt-10">
          <h2 id="estado-servicios" className="text-sm font-medium text-muted-foreground">
            Estado de los servicios
          </h2>
          <Suspense fallback={<StatusSkeleton />}>
            <ServiceStatus />
          </Suspense>
        </section>
      </main>
    </div>
  );
}

async function ServiceStatus() {
  const health = await fetchApiReadiness();

  if (!health.reachable) {
    return (
      <div role="status" className="mt-3 rounded-lg border bg-card p-4 text-sm">
        <StatusRow name="API (FastAPI)" status="error" detail={`Sin conexión: ${health.error}`} />
      </div>
    );
  }

  const { data } = health;
  return (
    <div role="status" className="mt-3 divide-y rounded-lg border bg-card text-sm">
      <StatusRow
        name="API (FastAPI)"
        status="ok"
        detail={`v${data.version} · entorno ${data.environment}`}
      />
      {Object.entries(data.checks).map(([name, check]) => (
        <StatusRow
          key={name}
          name={name}
          status={check.status}
          detail={check.detail ?? undefined}
        />
      ))}
    </div>
  );
}

const STATUS_LABEL = { ok: "Operativo", error: "Error", disabled: "Desactivado" } as const;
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
    <div className="flex flex-wrap items-center justify-between gap-2 p-4">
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
    <div className="mt-3 space-y-px rounded-lg border bg-card" aria-busy="true" aria-live="polite">
      <span className="sr-only">Comprobando servicios…</span>
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex items-center gap-3 p-4">
          <div className="size-2 animate-pulse rounded-full bg-muted" />
          <div className="h-4 w-40 animate-pulse rounded bg-muted" />
        </div>
      ))}
    </div>
  );
}
