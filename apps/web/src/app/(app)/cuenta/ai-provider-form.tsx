"use client";

import { Cloud, Cpu, ListChecks, LoaderCircle, TriangleAlert } from "lucide-react";
import { useState, useTransition } from "react";
import { toast } from "sonner";

import { updateAiProviderAction } from "@/app/(app)/actions";
import { Button } from "@/components/ui/button";
import { type AiProviderId, TYPICAL_TOKENS, typicalCostEur } from "@/lib/ai";
import { cn } from "@/lib/utils";

type Provider = {
  id: AiProviderId;
  label: string;
  external: boolean;
  available: boolean;
  model: string | null;
  eur_per_mtok_input: string | null;
  eur_per_mtok_output: string | null;
};

type Props = {
  current: AiProviderId;
  consentAt: string | null;
  providers: Provider[];
  usage: {
    documents_today: number;
    daily_limit: number;
    documents_month: number;
    questions_month: number;
    cost_month_eur: string;
    budget_eur: string;
  };
};

const eur = (value: number, digits = 2) =>
  new Intl.NumberFormat("es-ES", {
    style: "currency",
    currency: "EUR",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);

function description(p: Provider): string {
  if (p.id === "rules") {
    return "Gratis. Reglas programadas que se ejecutan en el servidor: el documento no sale de Finesba.";
  }
  if (!p.available) return "No está configurado en este servidor.";
  if (!p.external) {
    return `Modelo local${p.model ? ` (${p.model})` : ""}. El texto no sale de tu infraestructura y no tiene coste por uso.`;
  }
  return `Servicio externo de pago por uso${p.model ? ` (${p.model})` : ""}. Se le envía el texto de cada factura.`;
}

export function AiProviderForm({ current, consentAt, providers, usage }: Props) {
  const [selected, setSelected] = useState<AiProviderId>(current);
  const [consent, setConsent] = useState(false);
  const [pending, startTransition] = useTransition();

  const chosen = providers.find((p) => p.id === selected)!;
  const needsConsent = chosen.external;
  const unchanged = selected === current && !needsConsent;
  const icon = (p: Provider) => (p.id === "rules" ? ListChecks : p.external ? Cloud : Cpu);

  function save() {
    startTransition(async () => {
      const result = await updateAiProviderAction(selected, needsConsent && consent);
      if (result.status === "error") {
        toast.error(result.message);
        return;
      }
      toast.success(
        needsConsent
          ? `Las próximas facturas se leerán con ${chosen.label}.`
          : "Preferencia guardada.",
      );
      setConsent(false);
    });
  }

  return (
    <div className="grid gap-5">
      <fieldset className="grid gap-2">
        <legend className="sr-only">Cómo se leen tus facturas</legend>
        {providers.map((p) => {
          const Icon = icon(p);
          const price =
            p.external && p.available && p.eur_per_mtok_input && p.eur_per_mtok_output ? p : null;
          return (
            <label
              key={p.id}
              className={cn(
                "flex gap-3 rounded-lg border p-3 transition-colors",
                p.available
                  ? "cursor-pointer hover:bg-muted/50 has-checked:border-primary has-checked:bg-primary/5"
                  : "cursor-not-allowed opacity-60",
                "has-focus-visible:ring-[3px] has-focus-visible:ring-ring/50",
              )}
            >
              <input
                type="radio"
                name="proveedor-ia"
                value={p.id}
                checked={selected === p.id}
                disabled={!p.available || pending}
                onChange={() => {
                  setSelected(p.id);
                  setConsent(false);
                }}
                className="mt-0.5 size-4 shrink-0 accent-primary"
              />
              <span className="grid min-w-0 gap-0.5">
                <span className="flex items-center gap-2 text-sm font-medium">
                  <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                  {p.label}
                  {p.id === current ? (
                    <span className="rounded bg-muted px-1.5 py-0.5 text-[11px] font-normal text-muted-foreground">
                      En uso
                    </span>
                  ) : null}
                </span>
                <span className="text-xs text-muted-foreground">{description(p)}</span>
                {price ? (
                  <span className="text-xs text-muted-foreground">
                    {price.eur_per_mtok_input} € / millón de tokens de entrada y{" "}
                    {price.eur_per_mtok_output} € de salida: unos{" "}
                    {eur(typicalCostEur(price.eur_per_mtok_input!, price.eur_per_mtok_output!), 4)}{" "}
                    por factura (estimación con {TYPICAL_TOKENS.input.toLocaleString("es-ES")}{" "}
                    tokens de entrada y {TYPICAL_TOKENS.output} de salida).
                  </span>
                ) : null}
              </span>
            </label>
          );
        })}
      </fieldset>

      {needsConsent ? (
        <div className="grid gap-3 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 text-sm">
          <p className="flex gap-2 font-medium">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden="true" />
            Antes de usar {chosen.label}
          </p>
          <ul className="ml-6 grid list-disc gap-1 text-muted-foreground">
            <li>
              Se envía a {chosen.label} el <strong>texto</strong> extraído de cada factura que subas
              (no el archivo). Suele incluir nombres, NIF, direcciones e IBAN.
            </li>
            <li>
              Del asistente solo se envían las preguntas que las reglas no entienden: el texto de la
              pregunta, nunca los datos de tus facturas.
            </li>
            <li>
              {chosen.label} lo trata según sus propias condiciones, fuera de Finesba. Revísalas
              antes de aceptar.
            </li>
            <li>
              Cada factura o pregunta tiene un coste que se descuenta del límite mensual de tu
              espacio de trabajo. Si se alcanza, o si el servicio falla, se usan las reglas.
            </li>
            <li>Puedes retirar el permiso cuando quieras volviendo a «Reglas» u «Ollama».</li>
          </ul>
          <label className="flex cursor-pointer items-start gap-2.5">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              disabled={pending}
              className="mt-0.5 size-4 shrink-0 accent-primary"
            />
            <span>
              Acepto que el texto de mis facturas y de mis preguntas al asistente se envíe a{" "}
              {chosen.label}.
            </span>
          </label>
          {current === selected && consentAt ? (
            <p className="text-xs text-muted-foreground">
              Aceptado el {new Date(consentAt).toLocaleDateString("es-ES")}. Al guardar, se renueva.
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={save} disabled={pending || unchanged || (needsConsent && !consent)}>
          {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
          Guardar
        </Button>
        <p className="text-xs text-muted-foreground">
          Se aplica a las facturas que subas a partir de ahora y al volver a leer una.
        </p>
      </div>

      <dl className="grid gap-1 rounded-lg bg-muted/50 p-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-xs text-muted-foreground">Facturas leídas con IA este mes</dt>
          <dd className="font-medium tabular-nums">
            {usage.documents_month} · hoy {usage.documents_today} de {usage.daily_limit}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Preguntas al asistente con IA</dt>
          <dd className="font-medium tabular-nums">{usage.questions_month} este mes</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Coste estimado este mes</dt>
          <dd className="font-medium tabular-nums">
            {eur(Number(usage.cost_month_eur), 4)} de un límite de {eur(Number(usage.budget_eur))}
          </dd>
        </div>
        <p className="text-xs text-muted-foreground sm:col-span-3">
          Del espacio de trabajo activo; el límite cubre facturas y preguntas. El coste se calcula
          con los tokens que informa el proveedor y los precios configurados en el servidor; tu
          factura del proveedor es la referencia.
        </p>
      </dl>
    </div>
  );
}
