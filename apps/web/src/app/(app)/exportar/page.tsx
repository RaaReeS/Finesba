import { CircleAlert, Download, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { CategoryDot } from "@/components/invoices/payment-badge";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { listSuppliers } from "@/lib/api/catalog";
import { listCategories } from "@/lib/api/invoices";
import { EXPORT_FORMATS, MAX_EXPORT_ROWS, parseExportState } from "@/lib/exports/query";

export const metadata: Metadata = { title: "Exportar" };

const SUPPLIER_LIMIT = 100;

export default function ExportPage(props: PageProps<"/exportar">) {
  return (
    <div className="grid grid-cols-1 gap-6">
      <PageHeader
        title="Exportar"
        description="Descarga tus facturas en Excel, CSV, JSON o un informe PDF."
      />
      <Suspense fallback={<Skeleton className="h-[36rem] w-full rounded-xl" />}>
        <ExportForm searchParams={props.searchParams} />
      </Suspense>
    </div>
  );
}

async function ExportForm({
  searchParams,
}: {
  searchParams: PageProps<"/exportar">["searchParams"];
}) {
  const params = await searchParams;
  const state = parseExportState(params);
  const error = typeof params.error === "string" ? params.error : null;
  const [categories, suppliers] = await Promise.all([
    listCategories(),
    listSuppliers({ sort: "name", order: "asc", limit: SUPPLIER_LIMIT, offset: 0 }),
  ]);

  return (
    <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      {/* GET normal: la descarga funciona sin JavaScript y la página no cambia. */}
      <form action="/api/exportar" method="get" className="grid gap-6">
        {error ? <ExportError code={error} /> : null}

        <Card>
          <CardHeader>
            <CardTitle>Formato</CardTitle>
          </CardHeader>
          <CardContent>
            <fieldset className="grid gap-2 sm:grid-cols-2">
              <legend className="sr-only">Formato del archivo</legend>
              {EXPORT_FORMATS.map((f) => (
                <label
                  key={f.value}
                  className="flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors hover:bg-muted/50 has-checked:border-primary has-checked:bg-primary/5 has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50"
                >
                  <input
                    type="radio"
                    name="formato"
                    value={f.value}
                    defaultChecked={state.formato === f.value}
                    className="mt-0.5 size-4 shrink-0 accent-primary"
                  />
                  <span className="grid gap-0.5">
                    <span className="text-sm font-medium">{f.label}</span>
                    <span className="text-xs text-muted-foreground">{f.description}</span>
                  </span>
                </label>
              ))}
            </fieldset>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Qué facturas</CardTitle>
            <CardDescription>
              Sin marcar nada en una lista se incluyen todas. Las fechas son de emisión.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-6">
            <fieldset className="grid gap-2">
              <legend className="mb-2 text-sm font-medium">Periodo</legend>
              <div className="flex flex-wrap gap-3">
                <div className="grid gap-1.5">
                  <Label htmlFor="exportar-desde" className="text-xs text-muted-foreground">
                    Desde
                  </Label>
                  <Input
                    id="exportar-desde"
                    name="desde"
                    type="date"
                    defaultValue={state.desde}
                    className="w-44"
                  />
                </div>
                <div className="grid gap-1.5">
                  <Label htmlFor="exportar-hasta" className="text-xs text-muted-foreground">
                    Hasta
                  </Label>
                  <Input
                    id="exportar-hasta"
                    name="hasta"
                    type="date"
                    defaultValue={state.hasta}
                    className="w-44"
                  />
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                Con un periodo, las facturas sin fecha de emisión no se incluyen.
              </p>
            </fieldset>

            <fieldset className="grid gap-2">
              <legend className="mb-2 text-sm font-medium">Estado</legend>
              <ChoiceRow
                type="radio"
                name="estado"
                value="confirmadas"
                defaultChecked={!state.todas}
                label="Solo confirmadas"
                hint="Datos revisados por ti."
              />
              <ChoiceRow
                type="radio"
                name="estado"
                value="todas"
                defaultChecked={state.todas}
                label="Todas"
                hint="Incluye las pendientes de revisión: sus datos pueden no ser correctos."
              />
            </fieldset>

            <fieldset className="grid gap-2">
              <legend className="mb-2 text-sm font-medium">Categorías</legend>
              <div className="grid max-h-64 gap-1 overflow-y-auto rounded-lg border p-2 sm:grid-cols-2">
                {categories.map((c) => (
                  <ChoiceRow
                    key={c.id}
                    type="checkbox"
                    name="categoria"
                    value={c.id}
                    defaultChecked={state.categorias.includes(c.id)}
                    label={c.name}
                    dot={c.color}
                  />
                ))}
                <ChoiceRow
                  type="checkbox"
                  name="categoria"
                  value="ninguna"
                  defaultChecked={state.categorias.includes("ninguna")}
                  label="Sin categoría"
                />
              </div>
            </fieldset>

            <fieldset className="grid gap-2">
              <legend className="mb-2 text-sm font-medium">Proveedores</legend>
              {suppliers.items.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Aún no tienes proveedores: se crean al confirmar facturas.
                </p>
              ) : (
                <div className="grid max-h-64 gap-1 overflow-y-auto rounded-lg border p-2 sm:grid-cols-2">
                  {suppliers.items.map((s) => (
                    <ChoiceRow
                      key={s.id}
                      type="checkbox"
                      name="proveedor"
                      value={s.id}
                      defaultChecked={state.proveedores.includes(s.id)}
                      label={s.name}
                    />
                  ))}
                </div>
              )}
              {suppliers.total > SUPPLIER_LIMIT ? (
                <p className="text-xs text-muted-foreground">
                  Se muestran los {SUPPLIER_LIMIT} primeros por orden alfabético. Para otro
                  proveedor, exporta su selección desde la{" "}
                  <Link href="/facturas" className="underline underline-offset-2">
                    tabla de facturas
                  </Link>
                  .
                </p>
              ) : null}
            </fieldset>
          </CardContent>
        </Card>

        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" size="lg">
            <Download aria-hidden="true" />
            Descargar
          </Button>
          <p className="text-xs text-muted-foreground">
            Hasta {MAX_EXPORT_ROWS.toLocaleString("es-ES")} facturas por archivo.
          </p>
        </div>
      </form>

      <aside className="grid gap-4 lg:sticky lg:top-20">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ShieldCheck className="size-4 text-primary" aria-hidden="true" />
              Cómo se protegen los datos
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 text-sm text-muted-foreground">
            <p>
              Los textos que empiezan por <code>=</code>, <code>+</code>, <code>-</code> o{" "}
              <code>@</code> se guardan como texto, para que Excel no los ejecute como fórmulas (un
              documento podría traer una fórmula maliciosa en el nombre del proveedor).
            </p>
            <p>Los importes se exportan en la moneda de cada factura, sin convertir.</p>
            <p>Cada exportación queda registrada en la auditoría de tu cuenta.</p>
          </CardContent>
        </Card>
        <p className="px-1 text-xs text-muted-foreground">
          También puedes exportar solo algunas facturas: selecciónalas en la{" "}
          <Link href="/facturas" className="underline underline-offset-2">
            tabla de facturas
          </Link>{" "}
          y pulsa «Exportar».
        </p>
      </aside>
    </div>
  );
}

function ChoiceRow({
  type,
  name,
  value,
  defaultChecked,
  label,
  hint,
  dot,
}: {
  type: "radio" | "checkbox";
  name: string;
  value: string;
  defaultChecked: boolean;
  label: string;
  hint?: string;
  dot?: string | null;
}) {
  return (
    <label className="flex min-w-0 cursor-pointer items-start gap-2.5 rounded-md px-2 py-1.5 hover:bg-muted/50">
      <input
        type={type}
        name={name}
        value={value}
        defaultChecked={defaultChecked}
        className="mt-0.5 size-4 shrink-0 accent-primary"
      />
      <span className="grid min-w-0 gap-0.5">
        <span className="flex min-w-0 items-center gap-1.5 text-sm">
          {dot !== undefined ? <CategoryDot color={dot} /> : null}
          <span className="truncate">{label}</span>
        </span>
        {hint ? <span className="text-xs text-muted-foreground">{hint}</span> : null}
      </span>
    </label>
  );
}

function ExportError({ code }: { code: string }) {
  const message =
    code === "demasiadas"
      ? `Hay más de ${MAX_EXPORT_ROWS.toLocaleString("es-ES")} facturas con estos filtros. Acota el periodo o elige categorías o proveedores y exporta por partes.`
      : "Revisa el periodo: la fecha inicial no puede ser posterior a la final.";
  return (
    <Alert variant="destructive">
      <CircleAlert aria-hidden="true" />
      <AlertTitle>No se ha podido exportar</AlertTitle>
      <AlertDescription>{message}</AlertDescription>
    </Alert>
  );
}
