import { FileText } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { getMe } from "@/lib/api/me";

export const metadata: Metadata = { title: "Panel" };

export default function PanelPage() {
  return (
    <div className="grid gap-8">
      <Suspense fallback={<div className="h-14 w-72 animate-pulse rounded-md bg-muted" />}>
        <Greeting />
      </Suspense>

      {/* Estado vacío honesto: aún no existe la subida de facturas (Fase 4). */}
      <section
        aria-labelledby="sin-facturas"
        className="grid place-items-center gap-3 rounded-lg border border-dashed px-6 py-16 text-center"
      >
        <span className="grid size-10 place-items-center rounded-full bg-accent text-accent-foreground">
          <FileText className="size-5" aria-hidden="true" />
        </span>
        <h2 id="sin-facturas" className="font-medium">
          Todavía no hay facturas
        </h2>
        <p className="max-w-sm text-sm text-muted-foreground">
          La subida y el procesamiento de facturas estarán disponibles próximamente. Tu cuenta y tu
          espacio de trabajo ya están listos.
        </p>
      </section>
    </div>
  );
}

async function Greeting() {
  const me = await getMe();
  const org = me.organizations.find((o) => o.id === me.profile.default_organization_id);
  const firstName = me.profile.full_name?.split(" ")[0];
  return (
    <div>
      <h1 className="text-2xl font-semibold tracking-tight">
        {firstName ? `Hola, ${firstName}` : "Hola"}
      </h1>
      {org ? (
        <p className="mt-1 text-sm text-muted-foreground">
          Espacio de trabajo: <span className="font-medium text-foreground">{org.name}</span>
        </p>
      ) : null}
    </div>
  );
}
