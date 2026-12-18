"use client";

import { LoaderCircle, X } from "lucide-react";
import { useId, useState, useTransition } from "react";
import { toast } from "sonner";

import { updateDetailsAction } from "@/app/(app)/facturas/[id]/revisar/actions";
import { CategoryDot, PaymentBadge } from "@/components/invoices/payment-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { Category, InvoiceDetail, InvoiceDetailsPatch } from "@/lib/api/invoices";
import { todayInSpain } from "@/lib/dates";
import { formatDate } from "@/lib/format";

const NONE = "__ninguna__";
const MAX_TAGS = 20;

type Values = {
  tags: string[];
  notes: string;
  payment_status: "pending" | "paid";
  paid_at: string;
  category_id: string;
};

function valuesOf(detail: InvoiceDetail): Values {
  return {
    tags: detail.meta.tags,
    notes: detail.meta.notes ?? "",
    payment_status: detail.meta.payment_status,
    paid_at: detail.meta.paid_at ?? "",
    category_id: detail.fields.category_id ?? "",
  };
}

/**
 * Datos de gestión de la factura: etiquetas, notas y, si está confirmada, pago y
 * categoría. Se guardan aparte de los datos fiscales y no reabren la factura.
 */
export function InvoiceDetails({
  detail,
  categories,
  onSaved,
}: {
  detail: InvoiceDetail;
  categories: Category[];
  onSaved: (next: InvoiceDetail) => void;
}) {
  const validated = detail.status === "validated";
  const readOnly = !detail.can_write;
  const saved = valuesOf(detail);
  const [values, setValues] = useState<Values>(saved);
  const [baseline, setBaseline] = useState(detail.updated_at);
  const [tagInput, setTagInput] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [pending, startTransition] = useTransition();
  const id = useId();

  // Si la factura cambia por otra vía (guardar borrador, confirmar, reabrir), se
  // vuelve a partir de lo guardado.
  if (detail.updated_at !== baseline) {
    setBaseline(detail.updated_at);
    setValues(valuesOf(detail));
    setErrors({});
  }

  const patch: InvoiceDetailsPatch = {};
  if (JSON.stringify(values.tags) !== JSON.stringify(saved.tags)) patch.tags = values.tags;
  if (values.notes.trim() !== saved.notes.trim()) patch.notes = values.notes.trim() || null;
  if (validated) {
    if (values.category_id !== saved.category_id) {
      patch.category_id = values.category_id || null;
    }
    if (
      values.payment_status !== saved.payment_status ||
      (values.payment_status === "paid" && values.paid_at !== saved.paid_at)
    ) {
      patch.payment_status = values.payment_status;
      patch.paid_at = values.payment_status === "paid" ? values.paid_at || null : null;
    }
  }
  const dirty = Object.keys(patch).length > 0;

  function addTag(raw: string) {
    const tag = raw.trim().toLowerCase().replace(/\s+/g, " ");
    setTagInput("");
    if (!tag || values.tags.includes(tag)) return;
    if (values.tags.length >= MAX_TAGS) {
      setErrors({ tags: `Como máximo ${MAX_TAGS} etiquetas.` });
      return;
    }
    setErrors((current) =>
      Object.fromEntries(Object.entries(current).filter(([k]) => k !== "tags")),
    );
    setValues((v) => ({ ...v, tags: [...v.tags, tag] }));
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    // Una etiqueta escrita y sin confirmar con Intro también se guarda.
    const typed = tagInput.trim().toLowerCase().replace(/\s+/g, " ");
    const finalPatch =
      typed && !values.tags.includes(typed) ? { ...patch, tags: [...values.tags, typed] } : patch;
    if (typed) addTag(typed);
    startTransition(async () => {
      const result = await updateDetailsAction(detail.id, finalPatch, detail.updated_at);
      if (result.ok) {
        setErrors({});
        toast.success("Detalles guardados.");
        onSaved(result.data);
        return;
      }
      const fieldErrors = result.fieldErrors ?? {};
      if (result.code === "payment_date_in_future") fieldErrors.paid_at = result.message;
      // Los errores de una etiqueta concreta llegan como "tags.3".
      for (const key of Object.keys(fieldErrors)) {
        if (key.startsWith("tags.")) fieldErrors.tags = fieldErrors[key] ?? "Etiqueta no válida.";
      }
      setErrors(fieldErrors);
      if (result.code === "invoice_modified") {
        toast.error(result.message, {
          action: { label: "Recargar", onClick: () => window.location.reload() },
          duration: 15_000,
        });
      } else if (Object.keys(fieldErrors).length === 0) {
        toast.error(result.message);
      }
    });
  }

  return (
    <section aria-labelledby={`${id}-titulo`} className="grid gap-4 rounded-xl border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id={`${id}-titulo`} className="text-sm font-semibold">
            Organización y pago
          </h2>
          <p className="text-xs text-muted-foreground">
            Se guardan aparte: no cambian los datos fiscales ni reabren la factura.
          </p>
        </div>
        {validated ? <PaymentBadge status={detail.meta.effective_payment_status} /> : null}
      </div>
      <form className="grid gap-4" onSubmit={save} aria-label="Organización y pago">
        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-etiqueta`}>Etiquetas</Label>
          {values.tags.length > 0 ? (
            <ul className="flex flex-wrap gap-1.5" aria-label="Etiquetas de la factura">
              {values.tags.map((tag) => (
                <li
                  key={tag}
                  className="inline-flex items-center gap-0.5 rounded-full border bg-background py-0.5 pr-0.5 pl-2 text-xs"
                >
                  {tag}
                  {!readOnly ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon-xs"
                      className="rounded-full"
                      aria-label={`Quitar la etiqueta ${tag}`}
                      onClick={() =>
                        setValues((v) => ({ ...v, tags: v.tags.filter((t) => t !== tag) }))
                      }
                    >
                      <X aria-hidden="true" />
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : readOnly ? (
            <p className="text-sm text-muted-foreground">Sin etiquetas.</p>
          ) : null}
          {!readOnly ? (
            <Input
              id={`${id}-etiqueta`}
              value={tagInput}
              onChange={(e) => setTagInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === ",") {
                  e.preventDefault();
                  addTag(tagInput);
                }
              }}
              onBlur={() => tagInput.trim() && addTag(tagInput)}
              placeholder="Escribe y pulsa Intro (p. ej. «proyecto-a»)"
              maxLength={30}
              autoComplete="off"
              aria-invalid={errors.tags ? true : undefined}
              aria-describedby={errors.tags ? `${id}-etiqueta-error` : undefined}
            />
          ) : null}
          {errors.tags ? (
            <p id={`${id}-etiqueta-error`} className="text-xs text-destructive">
              {errors.tags}
            </p>
          ) : null}
        </div>

        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-notas`}>Notas internas</Label>
          <Textarea
            id={`${id}-notas`}
            value={values.notes}
            onChange={(e) => setValues((v) => ({ ...v, notes: e.target.value }))}
            disabled={readOnly || pending}
            maxLength={2000}
            rows={3}
            placeholder={readOnly ? undefined : "Solo las ve tu equipo."}
            aria-invalid={errors.notes ? true : undefined}
          />
          {errors.notes ? <p className="text-xs text-destructive">{errors.notes}</p> : null}
        </div>

        {validated ? (
          <>
            <div className="grid gap-1.5">
              <Label htmlFor={`${id}-categoria`}>Categoría</Label>
              <Select
                value={values.category_id || NONE}
                onValueChange={(v) =>
                  setValues((s) => ({ ...s, category_id: v === NONE ? "" : v }))
                }
                disabled={readOnly || pending}
              >
                <SelectTrigger id={`${id}-categoria`} className="w-full sm:w-72">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NONE}>Sin categoría</SelectItem>
                  {categories.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      <CategoryDot color={c.color} />
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <fieldset className="grid gap-2" disabled={readOnly || pending}>
              <legend className="mb-1 text-sm font-medium">Pago</legend>
              <RadioGroup
                value={values.payment_status}
                onValueChange={(v) =>
                  setValues((s) => ({
                    ...s,
                    payment_status: v as Values["payment_status"],
                    paid_at: v === "paid" && !s.paid_at ? todayInSpain() : s.paid_at,
                  }))
                }
                className="flex flex-wrap gap-4"
              >
                <div className="flex items-center gap-2">
                  <RadioGroupItem value="pending" id={`${id}-pendiente`} />
                  <Label htmlFor={`${id}-pendiente`} className="font-normal">
                    Pendiente
                    {detail.fields.due_date
                      ? ` (vence el ${formatDate(detail.fields.due_date)})`
                      : ""}
                  </Label>
                </div>
                <div className="flex items-center gap-2">
                  <RadioGroupItem value="paid" id={`${id}-pagada`} />
                  <Label htmlFor={`${id}-pagada`} className="font-normal">
                    Pagada
                  </Label>
                </div>
              </RadioGroup>
              {values.payment_status === "paid" ? (
                <div className="grid gap-1.5">
                  <Label htmlFor={`${id}-fecha-pago`}>Fecha de pago</Label>
                  <Input
                    id={`${id}-fecha-pago`}
                    type="date"
                    max={todayInSpain()}
                    value={values.paid_at}
                    onChange={(e) => setValues((s) => ({ ...s, paid_at: e.target.value }))}
                    className="w-full sm:w-48"
                    required
                    aria-invalid={errors.paid_at ? true : undefined}
                  />
                  {errors.paid_at ? (
                    <p className="text-xs text-destructive">{errors.paid_at}</p>
                  ) : null}
                </div>
              ) : null}
            </fieldset>
          </>
        ) : (
          <p className="text-xs text-muted-foreground">
            El pago se registra cuando la factura está confirmada.
          </p>
        )}

        {!readOnly ? (
          <div className="flex items-center justify-end gap-3">
            {dirty ? (
              <p className="text-xs text-muted-foreground" aria-live="polite">
                Cambios sin guardar.
              </p>
            ) : null}
            <Button
              type="submit"
              variant="outline"
              disabled={pending || (!dirty && !tagInput.trim())}
            >
              {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
              Guardar detalles
            </Button>
          </div>
        ) : null}
      </form>
    </section>
  );
}
