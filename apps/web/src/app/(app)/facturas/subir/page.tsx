import { Info } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { UploadHistory } from "@/components/documents/upload-history";
import { Uploader } from "@/components/documents/uploader";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { getMe } from "@/lib/api/me";

export const metadata: Metadata = { title: "Subir facturas" };

export default function UploadPage({ searchParams }: PageProps<"/facturas/subir">) {
  return (
    // grid-cols-1 (minmax(0, 1fr)): impide que una tabla ancha ensanche la página en móvil.
    <div className="grid grid-cols-1 gap-8">
      <PageHeader
        title="Subir facturas"
        description="Sube tus facturas en PDF o en foto. Puedes subir varias a la vez."
      />
      {/* Aviso honesto: la lectura automática funciona, pero puede fallar y aún no hay revisión. */}
      <Alert>
        <Info aria-hidden="true" />
        <AlertTitle>Los datos leídos son un borrador</AlertTitle>
        <AlertDescription>
          Finesba lee el texto de cada documento en sus propios servidores, sin enviarlo a servicios
          externos, y propone proveedor, fechas e importes. La lectura puede equivocarse o dejar
          campos vacíos: todo queda pendiente de revisión. La pantalla para revisar y confirmar cada
          factura llegará en la próxima versión.
        </AlertDescription>
      </Alert>
      <Suspense fallback={<Skeleton className="h-52 w-full rounded-xl" />}>
        <UploadArea />
      </Suspense>
      <section aria-labelledby="titulo-historial" className="grid grid-cols-1 gap-4">
        <h2 id="titulo-historial" className="text-lg font-semibold tracking-tight">
          Historial de subidas
        </h2>
        <Suspense fallback={<HistorySkeleton />}>
          <History searchParams={searchParams} />
        </Suspense>
      </section>
    </div>
  );
}

async function canWrite() {
  const me = await getMe();
  const org = me.organizations.find((o) => o.id === me.profile.default_organization_id);
  return org !== undefined && org.role !== "viewer";
}

async function UploadArea() {
  if (await canWrite()) return <Uploader />;
  return (
    <p className="rounded-xl border border-dashed px-6 py-10 text-center text-sm text-muted-foreground">
      Tu rol en este espacio de trabajo es de solo lectura: puedes consultar los documentos, pero no
      subir nuevos.
    </p>
  );
}

async function History({ searchParams }: Pick<PageProps<"/facturas/subir">, "searchParams">) {
  const { pagina } = await searchParams;
  const page = Math.max(1, Number.parseInt(typeof pagina === "string" ? pagina : "1", 10) || 1);
  return <UploadHistory page={page} canDelete={await canWrite()} />;
}

function HistorySkeleton() {
  return (
    <div className="grid gap-2" aria-busy="true">
      <span className="sr-only">Cargando historial…</span>
      {Array.from({ length: 4 }, (_, i) => (
        <Skeleton key={i} className="h-12 w-full" />
      ))}
    </div>
  );
}
