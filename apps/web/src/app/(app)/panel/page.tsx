import { FileText, Upload } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { EmptyState } from "@/components/app/empty-state";
import { PageHeader } from "@/components/app/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getMe } from "@/lib/api/me";

export const metadata: Metadata = { title: "Panel" };

export default function PanelPage() {
  return (
    <div className="grid gap-8">
      <Suspense fallback={<Skeleton className="h-14 w-72" />}>
        <Greeting />
      </Suspense>
      {/* Estado vacío honesto: el panel con datos reales llega con el procesamiento. */}
      <EmptyState
        icon={FileText}
        title="Todavía no hay facturas confirmadas"
        description="Sube tus facturas para tenerlas guardadas. Cuando la lectura automática esté disponible y confirmes sus datos, aquí verás tus gastos, vencimientos e IVA soportado."
        action={
          <Button asChild>
            <Link href="/facturas/subir">
              <Upload aria-hidden="true" />
              Subir facturas
            </Link>
          </Button>
        }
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
