import { FileText } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { EmptyState } from "@/components/app/empty-state";
import { PageHeader } from "@/components/app/page-header";
import { Skeleton } from "@/components/ui/skeleton";
import { getMe } from "@/lib/api/me";

export const metadata: Metadata = { title: "Panel" };

export default function PanelPage() {
  return (
    <div className="grid gap-8">
      <Suspense fallback={<Skeleton className="h-14 w-72" />}>
        <Greeting />
      </Suspense>
      {/* Estado vacío honesto: la subida de facturas llega en la Fase 4. */}
      <EmptyState
        icon={FileText}
        title="Todavía no hay facturas"
        description="La subida y el procesamiento de facturas estarán disponibles próximamente. Cuando confirmes tus primeras facturas, aquí verás tus gastos, vencimientos e IVA soportado."
      />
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
