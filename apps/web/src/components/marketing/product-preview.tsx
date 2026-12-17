import { CircleAlert, CircleCheck } from "lucide-react";

import { cn } from "@/lib/utils";

/**
 * Ilustración de la pantalla de revisión, construida en HTML (no es una captura).
 * Todos los datos son ficticios y así se indica en la propia ilustración.
 * Los importes cuadran: 120,00 + 25,20 (IVA 21 %) = 145,20.
 */
export function ProductPreview() {
  return (
    <figure
      className="overflow-hidden rounded-xl border bg-card shadow-[0_1px_0_0_var(--border),0_24px_48px_-24px_oklch(0.22_0.035_262/0.25)]"
      aria-label="Ilustración de la pantalla de revisión de Finesba con datos ficticios: a la izquierda la factura original con los datos resaltados y a la derecha los campos extraídos con sus comprobaciones."
      role="img"
    >
      <div className="flex items-center justify-between border-b bg-muted/50 px-4 py-2.5">
        <div className="flex items-center gap-1.5" aria-hidden="true">
          <span className="size-2.5 rounded-full bg-border" />
          <span className="size-2.5 rounded-full bg-border" />
          <span className="size-2.5 rounded-full bg-border" />
        </div>
        <span className="font-mono text-[11px] text-muted-foreground">
          Ilustración · datos ficticios
        </span>
      </div>

      <div className="grid md:grid-cols-[1.05fr_1fr]">
        {/* Documento original */}
        <div className="border-b bg-muted/30 p-4 sm:p-6 md:border-r md:border-b-0">
          <div className="mx-auto max-w-sm rounded-md border bg-white p-5 text-[11px] leading-relaxed text-slate-700 shadow-sm">
            <div className="flex items-start justify-between gap-4">
              <div>
                <Mark>
                  <p className="font-semibold text-slate-900">Papelería Ejemplo S.L.</p>
                </Mark>
                <p>C/ Inventada 12, 28000 Madrid</p>
                <Mark>
                  <p>CIF B00000000</p>
                </Mark>
              </div>
              <div className="text-right">
                <p className="text-xs font-semibold tracking-wide text-slate-900">FACTURA</p>
                <Mark>
                  <p>Nº 2026-0147</p>
                </Mark>
                <Mark>
                  <p>Fecha 03/11/2026</p>
                </Mark>
              </div>
            </div>
            <div className="mt-4 border-t border-slate-200 pt-3">
              <div className="flex justify-between">
                <span>Papel A4 80 g · 20 paquetes</span>
                <span>80,00</span>
              </div>
              <div className="flex justify-between">
                <span>Tóner impresora · 1 ud.</span>
                <span>40,00</span>
              </div>
            </div>
            <div className="mt-3 ml-auto w-40 space-y-0.5 border-t border-slate-200 pt-2">
              <Row label="Base imponible" value="120,00" mark />
              <Row label="IVA 21 %" value="25,20" mark />
              <Row label="Total" value="145,20 €" mark strong />
            </div>
            <Mark>
              <p className="mt-3">Vencimiento 03/12/2026</p>
            </Mark>
          </div>
        </div>

        {/* Datos extraídos */}
        <div className="grid content-start gap-3 p-4 text-sm sm:p-6">
          <p className="text-xs font-medium text-muted-foreground">Datos extraídos</p>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5">
            <Field label="Proveedor" value="Papelería Ejemplo S.L." wide />
            <Field label="CIF" value="B00000000" />
            <Field label="Nº factura" value="2026-0147" />
            <Field label="Base imponible" value="120,00 €" />
            <Field label="IVA (21 %)" value="25,20 €" />
            <Field label="Total" value="145,20 €" />
            <Field label="Vencimiento" value="03/12/2026" />
          </dl>
          <ul className="mt-1 grid gap-2 text-xs">
            <Check ok>Base + IVA = total</Check>
            <Check ok>Formato de CIF válido</Check>
            <Check>Proveedor nuevo: revisa sus datos</Check>
          </ul>
        </div>
      </div>
    </figure>
  );
}

function Mark({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="-mx-1 rounded-sm px-1 ring-1 ring-primary/50 [&+&]:mt-0.5"
      style={{ background: "color-mix(in oklch, var(--primary) 9%, transparent)" }}
    >
      {children}
    </div>
  );
}

function Row({
  label,
  value,
  mark,
  strong,
}: {
  label: string;
  value: string;
  mark?: boolean;
  strong?: boolean;
}) {
  const content = (
    <div className={cn("flex justify-between", strong && "font-semibold text-slate-900")}>
      <span>{label}</span>
      <span>{value}</span>
    </div>
  );
  return mark ? <Mark>{content}</Mark> : content;
}

function Field({ label, value, wide }: { label: string; value: string; wide?: boolean }) {
  return (
    <div className={cn("grid gap-0.5", wide && "col-span-2")}>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="tabular truncate rounded-md border bg-background px-2 py-1 font-medium">
        {value}
      </dd>
    </div>
  );
}

function Check({ ok, children }: { ok?: boolean; children: React.ReactNode }) {
  const Icon = ok ? CircleCheck : CircleAlert;
  return (
    <li className="flex items-center gap-2">
      <Icon
        className={cn("size-3.5 shrink-0", ok ? "text-success" : "text-warning")}
        aria-hidden="true"
      />
      <span className={ok ? "text-muted-foreground" : "text-foreground"}>{children}</span>
    </li>
  );
}
