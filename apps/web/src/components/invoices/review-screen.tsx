"use client";

import {
  CircleAlert,
  CircleCheck,
  Info,
  LoaderCircle,
  Lock,
  Plus,
  RefreshCw,
  TriangleAlert,
  Trash2,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useId, useMemo, useRef, useState, useTransition } from "react";
import { toast } from "sonner";

import {
  checkInvoiceAction,
  reopenInvoiceAction,
  saveInvoiceAction,
  validateInvoiceAction,
} from "@/app/(app)/facturas/[id]/revisar/actions";
import { reprocessDocumentAction } from "@/app/(app)/facturas/subir/actions";
import { StatusBadge } from "@/components/documents/status-badge";
import { DocumentViewer } from "@/components/invoices/document-viewer";
import { FieldOrigin } from "@/components/invoices/field-origin";
import { InvoiceDetails } from "@/components/invoices/invoice-details";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { extractionLabel, fallbackNote } from "@/lib/ai";
import type { Category, InvoiceAlert, InvoiceDetail, InvoiceDraft } from "@/lib/api/invoices";
import {
  AMOUNT_FIELDS,
  draftFromDetail,
  FIELD_LABELS,
  formatMoney,
  type ScalarField,
  sameAsExtracted,
  TAX_KIND_LABELS,
  toInput,
} from "@/lib/invoices/form";
import { cn } from "@/lib/utils";

type TaxKind = InvoiceDraft["taxes"][number]["kind"];
const NO_CATEGORY = "__ninguna__";
const CHECK_DELAY_MS = 600;

const dateTimeFormat = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "long",
  timeStyle: "short",
  timeZone: "Europe/Madrid",
});

export function ReviewScreen({
  initial,
  categories,
  history,
}: {
  initial: InvoiceDetail;
  categories: Category[];
  /** Historial (componente de servidor); se actualiza con `refresh()` tras cada cambio. */
  history: React.ReactNode;
}) {
  const router = useRouter();
  const [detail, setDetail] = useState(initial);
  const [draft, setDraft] = useState<InvoiceDraft>(() => draftFromDetail(initial));
  const [saved, setSaved] = useState<InvoiceDraft>(() => draftFromDetail(initial));
  const [alerts, setAlerts] = useState<InvoiceAlert[]>(initial.alerts);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [acknowledged, setAcknowledged] = useState(false);
  const [checking, setChecking] = useState(false);
  const [pending, startTransition] = useTransition();
  const checkSeq = useRef(0);
  // Borrador al que corresponden las alertas que se muestran.
  const checkedDraft = useRef(JSON.stringify(draftFromDetail(initial)));

  const editable = detail.can_edit;
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);
  const errors = alerts.filter((a) => a.severity === "error");
  const warnings = alerts.filter((a) => a.severity === "warning");

  // Comprobación en vivo (en el servidor, con Decimal) tras una pausa al escribir.
  useEffect(() => {
    const key = JSON.stringify(draft);
    const seq = ++checkSeq.current; // invalida cualquier comprobación anterior en curso
    if (!editable || key === checkedDraft.current) {
      setChecking(false);
      return;
    }
    const timer = window.setTimeout(async () => {
      setChecking(true);
      const result = await checkInvoiceAction(detail.id, draft, detail.updated_at);
      if (seq !== checkSeq.current) return; // llegó tarde: ya hay otra comprobación
      setChecking(false);
      checkedDraft.current = key;
      if (result.ok) {
        setAlerts(result.data);
        setFieldErrors({});
        setAcknowledged(false);
      } else if (result.fieldErrors) {
        setFieldErrors(result.fieldErrors);
      }
    }, CHECK_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [draft, editable, detail.id, detail.updated_at]);

  // Avisa antes de salir con cambios sin guardar.
  useEffect(() => {
    if (!dirty || !editable) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, editable]);

  function update<K extends keyof InvoiceDraft>(key: K, value: InvoiceDraft[K]) {
    setDraft((d) => ({ ...d, [key]: value }));
  }

  function updateTax(index: number, key: keyof InvoiceDraft["taxes"][number], value: string) {
    setDraft((d) => ({
      ...d,
      taxes: d.taxes.map((t, i) => (i === index ? { ...t, [key]: value } : t)),
    }));
  }

  function applyResult(next: InvoiceDetail) {
    const nextDraft = draftFromDetail(next);
    checkedDraft.current = JSON.stringify(nextDraft);
    setDetail(next);
    setDraft(nextDraft);
    setSaved(nextDraft);
    setAlerts(next.alerts);
    setFieldErrors({});
    setAcknowledged(false);
  }

  function detailsSaved(next: InvoiceDetail) {
    // Con la factura en edición solo cambia la versión (updated_at) y los datos de
    // gestión: el borrador que se está escribiendo se respeta.
    if (editable) setDetail(next);
    else applyResult(next);
  }

  function handleFailure(result: {
    code: string;
    message: string;
    fieldErrors?: Record<string, string>;
    alerts?: InvoiceAlert[];
  }) {
    if (result.fieldErrors) setFieldErrors(result.fieldErrors);
    if (result.alerts?.length) {
      // Sustituye solo las alertas de la misma gravedad que han bloqueado la acción.
      const severities = new Set(result.alerts.map((a) => a.severity));
      setAlerts((current) => [
        ...result.alerts!,
        ...current.filter((a) => !severities.has(a.severity)),
      ]);
    }
    if (result.code === "invoice_modified") {
      toast.error(result.message, {
        action: { label: "Recargar", onClick: () => window.location.reload() },
        duration: 15_000,
      });
      return;
    }
    toast.error(result.message);
  }

  function save() {
    startTransition(async () => {
      const result = await saveInvoiceAction(detail.id, draft, detail.updated_at);
      if (result.ok) {
        applyResult(result.data);
        toast.success("Borrador guardado.");
      } else handleFailure(result);
    });
  }

  function confirm() {
    startTransition(async () => {
      const result = await validateInvoiceAction(detail.id, draft, detail.updated_at, acknowledged);
      if (!result.ok) {
        handleFailure(result);
        return;
      }
      setSaved(draft); // evita el aviso de cambios sin guardar al navegar
      const next = result.data.nextReviewId;
      if (next) {
        toast.success("Factura confirmada. Abriendo la siguiente pendiente…");
        router.push(`/facturas/${next}/revisar`);
      } else {
        toast.success("Factura confirmada. No quedan facturas pendientes de revisión.");
        applyResult(result.data.invoice);
        router.refresh();
      }
    });
  }

  function reopen() {
    startTransition(async () => {
      const result = await reopenInvoiceAction(detail.id, detail.updated_at);
      if (result.ok) {
        applyResult(result.data);
        toast.success("Factura reabierta: ya puedes editarla.");
      } else handleFailure(result);
    });
  }

  /** Aplica el valor que propone una comprobación (siempre a petición de la persona). */
  function applySuggestion(alert: InvoiceAlert) {
    const expected = alert.details.expected;
    const suggestedBase = alert.details.suggested_base;
    const index = typeof alert.details.index === "number" ? alert.details.index : null;
    if (
      alert.code === "incomplete_tax_line" &&
      typeof suggestedBase === "string" &&
      index !== null
    ) {
      updateTax(index, "base", toInput(suggestedBase));
    } else if (
      alert.code === "tax_line_mismatch" &&
      typeof expected === "string" &&
      index !== null
    ) {
      updateTax(index, "amount", toInput(expected));
    } else if (typeof expected === "string") {
      const field = {
        totals_mismatch: "total",
        tax_total_mismatch: "tax_total",
        withholding_mismatch: "withholding_total",
        bases_mismatch: "subtotal",
      }[alert.code] as ScalarField | undefined;
      if (field) update(field, toInput(expected));
    }
  }

  const title = detail.fields.supplier_name || detail.document?.original_filename || "Factura";
  const total = detail.fields.total
    ? formatMoney(detail.fields.total, detail.fields.currency)
    : null;

  const form = (
    <InvoiceForm
      detail={detail}
      draft={draft}
      categories={categories}
      editable={editable && !pending}
      alerts={alerts}
      fieldErrors={fieldErrors}
      onChange={update}
      onTaxChange={updateTax}
      onAddTax={() =>
        update("taxes", [...draft.taxes, { kind: "iva", rate: "21", base: "", amount: "" }])
      }
      onRemoveTax={(i) =>
        update(
          "taxes",
          draft.taxes.filter((_, index) => index !== i),
        )
      }
    />
  );

  return (
    <div data-layout="wide" className="grid grid-cols-1 gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm text-muted-foreground">
            <Link href="/facturas" className="underline-offset-4 hover:underline">
              Facturas
            </Link>{" "}
            / Revisar factura
          </p>
          <h1 className="mt-1 truncate text-2xl font-semibold tracking-tight">{title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
            <StatusBadge status={detail.status} />
            {total ? (
              <span className="font-medium text-foreground tabular-nums">{total}</span>
            ) : null}
            {detail.extraction ? <span>{extractionLabel(detail.extraction)}</span> : null}
            {detail.extraction && fallbackNote(detail.extraction) ? (
              <span className="text-amber-700 dark:text-amber-400">
                {fallbackNote(detail.extraction)}
              </span>
            ) : null}
          </div>
        </div>
        {editable && detail.can_write && detail.document ? (
          <ReprocessButton documentId={detail.document.id} />
        ) : null}
      </div>

      {detail.status === "validated" ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-success/30 bg-success/8 px-4 py-3 text-sm">
          <p className="flex items-center gap-2">
            <Lock className="size-4 text-success" aria-hidden="true" />
            Confirmada
            {detail.validated_at
              ? ` el ${dateTimeFormat.format(new Date(detail.validated_at))}`
              : ""}
            . Ya cuenta en tus datos.
          </p>
          {detail.can_write ? (
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button variant="outline" size="sm" disabled={pending}>
                  Reabrir para editar
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>¿Reabrir esta factura?</AlertDialogTitle>
                  <AlertDialogDescription>
                    Volverá a estar pendiente de revisión y dejará de contar en tus datos hasta que
                    la confirmes de nuevo.
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Cancelar</AlertDialogCancel>
                  <AlertDialogAction onClick={reopen}>Reabrir</AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          ) : null}
        </div>
      ) : null}
      {detail.status === "failed" && detail.processing_error ? (
        <div className="rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm">
          <p className="font-medium text-destructive">No se ha podido leer el documento</p>
          <p className="mt-1 text-muted-foreground">
            {detail.processing_error} Puedes introducir los datos a mano mirando el documento.
          </p>
        </div>
      ) : null}
      {!detail.can_write ? (
        <p className="rounded-xl border px-4 py-3 text-sm text-muted-foreground">
          Tu rol en este espacio de trabajo es de solo lectura: puedes consultar la factura, pero no
          modificarla.
        </p>
      ) : null}

      {/* Escritorio: documento y datos lado a lado. Móvil: pestañas. */}
      <Tabs defaultValue="datos" className="grid grid-cols-1 gap-4">
        <TabsList className="w-full lg:hidden">
          <TabsTrigger value="documento">Documento</TabsTrigger>
          <TabsTrigger value="datos">Datos</TabsTrigger>
        </TabsList>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
          <TabsContent
            value="documento"
            forceMount
            className="mt-0 data-[state=inactive]:hidden lg:sticky lg:top-4 lg:block lg:h-[calc(100svh-7rem)] lg:data-[state=inactive]:block"
          >
            {detail.document ? (
              <DocumentViewer
                documentId={detail.document.id}
                filename={detail.document.original_filename}
                pageCount={detail.document.page_count}
              />
            ) : (
              <p className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">
                El documento original se ha eliminado.
              </p>
            )}
          </TabsContent>
          <TabsContent
            value="datos"
            forceMount
            className="mt-0 grid grid-cols-1 gap-6 data-[state=inactive]:hidden lg:data-[state=inactive]:grid"
          >
            {detail.status !== "pending_processing" && detail.status !== "processing" ? (
              <AlertsPanel
                alerts={alerts}
                checking={checking}
                editable={editable}
                onApply={applySuggestion}
              />
            ) : (
              <p className="flex items-center gap-2 rounded-xl border px-4 py-3 text-sm text-muted-foreground">
                <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
                El documento se está procesando. Vuelve en unos segundos.
              </p>
            )}
            {form}
            {editable ? (
              <div className="sticky bottom-0 z-10 -mx-1 grid gap-3 rounded-xl border bg-card/95 p-4 shadow-sm backdrop-blur">
                {warnings.length > 0 && errors.length === 0 ? (
                  <div className="flex items-start gap-2 text-sm">
                    <Checkbox
                      id="avisos-revisados"
                      checked={acknowledged}
                      onCheckedChange={(v) => setAcknowledged(v === true)}
                      className="mt-0.5"
                    />
                    <Label htmlFor="avisos-revisados" className="leading-snug font-normal">
                      He revisado{" "}
                      {warnings.length === 1 ? "el aviso" : `los ${warnings.length} avisos`} y los
                      datos son correctos.
                    </Label>
                  </div>
                ) : null}
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-xs text-muted-foreground" aria-live="polite">
                    {errors.length > 0
                      ? `Corrige ${errors.length === 1 ? "el error" : `los ${errors.length} errores`} para poder confirmar.`
                      : dirty
                        ? "Hay cambios sin guardar."
                        : "Sin cambios pendientes."}
                  </p>
                  <div className="flex gap-2">
                    <Button variant="outline" onClick={save} disabled={pending || !dirty}>
                      Guardar borrador
                    </Button>
                    <Button
                      onClick={confirm}
                      disabled={
                        pending ||
                        checking ||
                        errors.length > 0 ||
                        (warnings.length > 0 && !acknowledged)
                      }
                    >
                      {pending ? (
                        <LoaderCircle className="animate-spin" aria-hidden="true" />
                      ) : null}
                      Confirmar factura
                    </Button>
                  </div>
                </div>
              </div>
            ) : null}
            {detail.status !== "pending_processing" && detail.status !== "processing" ? (
              <InvoiceDetails detail={detail} categories={categories} onSaved={detailsSaved} />
            ) : null}
            {history}
          </TabsContent>
        </div>
      </Tabs>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Volver a leer el documento
// ---------------------------------------------------------------------------
function ReprocessButton({ documentId }: { documentId: string }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  function reprocess() {
    startTransition(async () => {
      const result = await reprocessDocumentAction(documentId);
      if (!result.ok) {
        toast.error(result.message);
        return;
      }
      toast.success("El documento se está leyendo de nuevo.");
      router.push("/facturas/subir");
    });
  }
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="outline" disabled={pending}>
          <RefreshCw aria-hidden="true" />
          Volver a leer
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>¿Volver a leer el documento?</AlertDialogTitle>
          <AlertDialogDescription>
            Los datos de esta factura se sustituirán por una lectura nueva del documento. Se
            perderán las correcciones que hayas hecho en el borrador.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancelar</AlertDialogCancel>
          <AlertDialogAction onClick={reprocess}>Volver a leer</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

// ---------------------------------------------------------------------------
// Comprobaciones
// ---------------------------------------------------------------------------
const SEVERITY = {
  error: { icon: CircleAlert, className: "text-destructive", label: "Error" },
  warning: { icon: TriangleAlert, className: "text-warning", label: "Aviso" },
  info: { icon: Info, className: "text-muted-foreground", label: "Información" },
} as const;

function suggestionLabel(alert: InvoiceAlert): string | null {
  const value =
    typeof alert.details.suggested_base === "string"
      ? alert.details.suggested_base
      : typeof alert.details.expected === "string"
        ? alert.details.expected
        : null;
  if (!value) return null;
  const supported = [
    "totals_mismatch",
    "tax_total_mismatch",
    "withholding_mismatch",
    "bases_mismatch",
    "tax_line_mismatch",
    "incomplete_tax_line",
  ];
  return supported.includes(alert.code) ? `Usar ${toInput(value)}` : null;
}

function AlertsPanel({
  alerts,
  checking,
  editable,
  onApply,
}: {
  alerts: InvoiceAlert[];
  checking: boolean;
  editable: boolean;
  onApply: (alert: InvoiceAlert) => void;
}) {
  return (
    <section aria-labelledby="titulo-comprobaciones" className="rounded-xl border bg-card">
      <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
        <h2 id="titulo-comprobaciones" className="text-sm font-semibold">
          Comprobaciones
        </h2>
        {checking ? (
          <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" />
            Comprobando…
          </span>
        ) : null}
      </div>
      {alerts.length === 0 ? (
        <p className="flex items-center gap-2 px-4 py-3 text-sm">
          <CircleCheck className="size-4 text-success" aria-hidden="true" />
          Los importes cuadran y no se han encontrado incidencias.
        </p>
      ) : (
        <ul className="divide-y" aria-live="polite">
          {alerts.map((alert, i) => {
            const { icon: Icon, className, label } = SEVERITY[alert.severity];
            const suggestion = editable ? suggestionLabel(alert) : null;
            return (
              <li
                key={`${alert.code}-${alert.field}-${i}`}
                className="flex gap-3 px-4 py-3 text-sm"
              >
                <Icon className={cn("mt-0.5 size-4 shrink-0", className)} aria-hidden="true" />
                <div className="min-w-0 flex-1">
                  <p>
                    <span className="sr-only">{label}: </span>
                    {alert.message}
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-2">
                    {suggestion ? (
                      <Button size="xs" variant="outline" onClick={() => onApply(alert)}>
                        {suggestion}
                      </Button>
                    ) : null}
                    {alert.field ? (
                      <Button
                        size="xs"
                        variant="ghost"
                        onClick={() => document.getElementById(`campo-${alert.field}`)?.focus()}
                      >
                        Ir al campo
                      </Button>
                    ) : null}
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

// ---------------------------------------------------------------------------
// Formulario
// ---------------------------------------------------------------------------
function InvoiceForm({
  detail,
  draft,
  categories,
  editable,
  alerts,
  fieldErrors,
  onChange,
  onTaxChange,
  onAddTax,
  onRemoveTax,
}: {
  detail: InvoiceDetail;
  draft: InvoiceDraft;
  categories: Category[];
  editable: boolean;
  alerts: InvoiceAlert[];
  fieldErrors: Record<string, string>;
  onChange: <K extends keyof InvoiceDraft>(key: K, value: InvoiceDraft[K]) => void;
  onTaxChange: (index: number, key: keyof InvoiceDraft["taxes"][number], value: string) => void;
  onAddTax: () => void;
  onRemoveTax: (index: number) => void;
}) {
  const extraction = detail.extraction;
  const problems = useMemo(() => {
    const map: Record<string, { message: string; severity: InvoiceAlert["severity"] }> = {};
    for (const a of alerts) {
      if (a.field && a.severity !== "info" && !map[a.field]) map[a.field] = a;
    }
    for (const [field, message] of Object.entries(fieldErrors)) {
      map[field] = { message, severity: "error" };
    }
    return map;
  }, [alerts, fieldErrors]);

  function field(name: ScalarField, props: Partial<React.ComponentProps<typeof Input>> = {}) {
    const extracted = extraction?.values[name];
    return (
      <Field
        name={name}
        label={FIELD_LABELS[name]}
        value={draft[name]}
        onChange={(v) => onChange(name, v)}
        disabled={!editable}
        problem={problems[name]}
        required={name === "supplier_name" || name === "issue_date" || name === "total"}
        origin={
          <FieldOrigin
            extraction={extraction}
            evidenceKey={name}
            same={sameAsExtracted(name, draft[name], extracted)}
            hasValue={draft[name].trim() !== ""}
            extractedDisplay={
              extracted === null || extracted === undefined
                ? null
                : AMOUNT_FIELDS.has(name)
                  ? toInput(String(extracted))
                  : String(extracted)
            }
          />
        }
        inputProps={props}
      />
    );
  }

  const amount = { inputMode: "decimal" as const, className: "text-right tabular-nums" };

  return (
    <form
      className="grid grid-cols-1 gap-6"
      onSubmit={(e) => e.preventDefault()}
      aria-label="Datos de la factura"
    >
      <FormSection title="Proveedor">
        <div className="sm:col-span-2">{field("supplier_name", { autoComplete: "off" })}</div>
        {field("supplier_tax_id", { autoComplete: "off", className: "uppercase" })}
        {field("supplier_iban", { autoComplete: "off", className: "uppercase" })}
      </FormSection>

      <FormSection title="Factura">
        {field("invoice_number", { autoComplete: "off" })}
        <CategorySelect
          categories={categories}
          value={draft.category_id}
          disabled={!editable}
          onChange={(v) => onChange("category_id", v)}
        />
        {field("issue_date", { type: "date" })}
        {field("due_date", { type: "date" })}
      </FormSection>

      <FormSection title="Cliente" description="Normalmente, tú o tu empresa.">
        {field("customer_name", { autoComplete: "off" })}
        {field("customer_tax_id", { autoComplete: "off", className: "uppercase" })}
      </FormSection>

      <FormSection
        title="Importes"
        description={`En ${draft.currency || "EUR"}. Escribe los decimales con coma: 1.234,56`}
      >
        {field("subtotal", amount)}
        {field("tax_total", amount)}
        {field("withholding_total", amount)}
        {field("total", amount)}
        {field("currency", { maxLength: 3, className: "uppercase", autoComplete: "off" })}
      </FormSection>

      <section
        aria-labelledby="titulo-impuestos"
        className="grid gap-3 rounded-xl border bg-card p-4"
      >
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 id="titulo-impuestos" className="text-sm font-semibold">
              Desglose de impuestos
            </h2>
            <p className="text-xs text-muted-foreground">Una línea por tipo de impuesto.</p>
          </div>
          {editable ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={onAddTax}
              disabled={draft.taxes.length >= 20}
            >
              <Plus aria-hidden="true" />
              Añadir línea
            </Button>
          ) : null}
        </div>
        {draft.taxes.length === 0 ? (
          <p className="text-sm text-muted-foreground">Sin líneas de impuestos.</p>
        ) : (
          <ul className="grid gap-3">
            {draft.taxes.map((tax, index) => (
              <TaxRow
                key={index}
                index={index}
                tax={tax}
                editable={editable}
                problems={problems}
                extraction={extraction}
                onChange={(key, value) => onTaxChange(index, key, value)}
                onRemove={() => onRemoveTax(index)}
              />
            ))}
          </ul>
        )}
      </section>
    </form>
  );
}

function FormSection({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: React.ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="grid gap-4 rounded-xl border bg-card p-4">
      <div>
        <h2 id={id} className="text-sm font-semibold">
          {title}
        </h2>
        {description ? <p className="text-xs text-muted-foreground">{description}</p> : null}
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">{children}</div>
    </section>
  );
}

function Field({
  name,
  label,
  value,
  onChange,
  disabled,
  problem,
  required,
  origin,
  inputProps,
}: {
  name: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  disabled: boolean;
  problem?: { message: string; severity: InvoiceAlert["severity"] };
  required?: boolean;
  origin?: React.ReactNode;
  inputProps?: Partial<React.ComponentProps<typeof Input>>;
}) {
  const id = `campo-${name}`;
  const messageId = `${id}-mensaje`;
  return (
    <div className="grid content-start gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={id}>
          {label}
          {required ? (
            <span className="text-destructive" aria-hidden="true">
              {" "}
              *
            </span>
          ) : null}
        </Label>
        {origin}
      </div>
      <Input
        id={id}
        name={name}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
        required={required}
        aria-invalid={problem?.severity === "error" ? true : undefined}
        aria-describedby={problem ? messageId : undefined}
        {...inputProps}
        className={cn(problem?.severity === "warning" && "border-warning", inputProps?.className)}
      />
      {problem ? (
        <p
          id={messageId}
          className={cn(
            "text-xs",
            problem.severity === "error" ? "text-destructive" : "text-foreground/80",
          )}
        >
          {problem.message}
        </p>
      ) : null}
    </div>
  );
}

function CategorySelect({
  categories,
  value,
  disabled,
  onChange,
}: {
  categories: Category[];
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <div className="grid content-start gap-1.5">
      <Label htmlFor="campo-category_id">{FIELD_LABELS.category_id}</Label>
      <Select
        value={value || NO_CATEGORY}
        onValueChange={(v) => onChange(v === NO_CATEGORY ? "" : v)}
        disabled={disabled}
      >
        <SelectTrigger id="campo-category_id" className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={NO_CATEGORY}>Sin categoría</SelectItem>
          {categories.map((c) => (
            <SelectItem key={c.id} value={c.id}>
              {c.name}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function TaxRow({
  index,
  tax,
  editable,
  problems,
  extraction,
  onChange,
  onRemove,
}: {
  index: number;
  tax: InvoiceDraft["taxes"][number];
  editable: boolean;
  problems: Record<string, { message: string; severity: InvoiceAlert["severity"] }>;
  extraction: InvoiceDetail["extraction"];
  onChange: (key: keyof InvoiceDraft["taxes"][number], value: string) => void;
  onRemove: () => void;
}) {
  const prefix = `taxes.${index}`;
  const problem =
    problems[`${prefix}.rate`] ?? problems[`${prefix}.base`] ?? problems[`${prefix}.amount`];
  const evidence = extraction?.evidence[prefix];
  return (
    <li className="grid gap-2 rounded-lg border p-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-muted-foreground">
          Línea {index + 1}
          {evidence ? (
            <span className="ml-2 font-normal">
              · leída en la página {evidence.page}: «{evidence.text}»
            </span>
          ) : null}
        </p>
        {editable ? (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="size-7 text-muted-foreground hover:text-destructive"
            onClick={onRemove}
            aria-label={`Quitar la línea de impuesto ${index + 1}`}
          >
            <Trash2 aria-hidden="true" />
          </Button>
        ) : null}
      </div>
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,0.8fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <div className="col-span-3 grid gap-1 sm:col-span-1">
          <Label htmlFor={`campo-${prefix}.kind`} className="text-xs">
            Impuesto
          </Label>
          <Select
            value={tax.kind}
            onValueChange={(v) => onChange("kind", v as TaxKind)}
            disabled={!editable}
          >
            <SelectTrigger id={`campo-${prefix}.kind`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(TAX_KIND_LABELS).map(([kind, label]) => (
                <SelectItem key={kind} value={kind}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        {(["rate", "base", "amount"] as const).map((key) => (
          <div key={key} className="grid gap-1">
            <Label htmlFor={`campo-${prefix}.${key}`} className="text-xs">
              {{ rate: "Tipo %", base: "Base", amount: "Cuota" }[key]}
            </Label>
            <Input
              id={`campo-${prefix}.${key}`}
              value={tax[key]}
              onChange={(e) => onChange(key, e.target.value)}
              disabled={!editable}
              inputMode="decimal"
              className="text-right tabular-nums"
              aria-invalid={problems[`${prefix}.${key}`]?.severity === "error" ? true : undefined}
            />
          </div>
        ))}
      </div>
      {problem ? (
        <p
          className={cn(
            "text-xs",
            problem.severity === "error" ? "text-destructive" : "text-foreground/80",
          )}
        >
          {problem.message}
        </p>
      ) : null}
    </li>
  );
}
