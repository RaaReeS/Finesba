"use client";

import { LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState, useTransition } from "react";
import { toast } from "sonner";

import {
  createSupplierAction,
  type SupplierActionResult,
  updateSupplierAction,
} from "@/app/(app)/proveedores/actions";
import { CategoryDot } from "@/components/invoices/payment-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { SupplierDetail, SupplierForm } from "@/lib/api/catalog";

const NONE = "__ninguna__";

export const EMPTY_SUPPLIER: SupplierForm = {
  name: "",
  tax_id: "",
  iban: "",
  email: "",
  phone: "",
  address: "",
  notes: "",
  default_category_id: "",
};

export function formFromSupplier(s: SupplierDetail): SupplierForm {
  return {
    name: s.name,
    tax_id: s.tax_id ?? "",
    iban: s.iban ?? "",
    email: s.email ?? "",
    phone: s.phone ?? "",
    address: s.address ?? "",
    notes: s.notes ?? "",
    default_category_id: s.default_category?.id ?? "",
  };
}

type Props = {
  categories: { id: string; name: string; color: string | null }[];
  /** Sin proveedor: alta. Con proveedor: edición. */
  supplier?: SupplierDetail;
  readOnly?: boolean;
  onSaved?: (supplier: SupplierDetail) => void;
};

/** Formulario de proveedor. El API normaliza y valida NIF, IBAN y correo. */
export function SupplierFormFields({ categories, supplier, readOnly = false, onSaved }: Props) {
  const router = useRouter();
  const [form, setForm] = useState<SupplierForm>(
    supplier ? formFromSupplier(supplier) : EMPTY_SUPPLIER,
  );
  const [current, setCurrent] = useState(supplier);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [existingId, setExistingId] = useState<string>();
  const [pending, startTransition] = useTransition();
  const ids = useId();

  const saved = current ? formFromSupplier(current) : EMPTY_SUPPLIER;
  const dirty = JSON.stringify(form) !== JSON.stringify(saved);

  function set<K extends keyof SupplierForm>(key: K, value: SupplierForm[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  function handle(result: SupplierActionResult) {
    if (result.ok) {
      setErrors({});
      setExistingId(undefined);
      return true;
    }
    setErrors(result.fieldErrors ?? {});
    setExistingId(result.existingId);
    if (result.code === "supplier_modified") {
      toast.error(result.message, {
        action: { label: "Recargar", onClick: () => window.location.reload() },
      });
    } else if (!result.fieldErrors || Object.keys(result.fieldErrors).length === 0) {
      toast.error(result.message);
    }
    return false;
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    startTransition(async () => {
      if (current) {
        const result = await updateSupplierAction(current.id, form, current.updated_at);
        if (handle(result) && result.ok) {
          setCurrent(result.supplier);
          setForm(formFromSupplier(result.supplier));
          toast.success("Proveedor guardado.");
          onSaved?.(result.supplier);
        }
      } else {
        const result = await createSupplierAction(form);
        if (handle(result) && result.ok) {
          toast.success("Proveedor creado.");
          onSaved?.(result.supplier);
          router.push(`/proveedores/${result.supplier.id}`);
        }
      }
    });
  }

  function field(
    key: Exclude<keyof SupplierForm, "default_category_id" | "notes">,
    label: string,
    props: React.ComponentProps<typeof Input> = {},
  ) {
    const id = `${ids}-${key}`;
    const error = errors[key];
    return (
      <div className="grid content-start gap-1.5">
        <Label htmlFor={id}>
          {label}
          {key === "name" ? (
            <span className="text-destructive" aria-hidden="true">
              {" "}
              *
            </span>
          ) : null}
        </Label>
        <Input
          id={id}
          value={form[key]}
          onChange={(e) => set(key, e.target.value)}
          disabled={readOnly || pending}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          required={key === "name"}
          {...props}
        />
        {error ? (
          <p id={`${id}-error`} className="text-xs text-destructive">
            {error}
            {key === "tax_id" && existingId ? (
              <>
                {" "}
                <Link
                  href={`/proveedores/${existingId}`}
                  className="font-medium underline underline-offset-2"
                >
                  Abrir ese proveedor
                </Link>
              </>
            ) : null}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="grid gap-4" aria-label="Datos del proveedor">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          {field("name", "Nombre o razón social", { maxLength: 200, autoComplete: "off" })}
        </div>
        {field("tax_id", "NIF/CIF", { maxLength: 20, autoComplete: "off", className: "uppercase" })}
        {field("iban", "IBAN", { maxLength: 42, autoComplete: "off", className: "uppercase" })}
        {field("email", "Correo electrónico", { type: "email", maxLength: 254 })}
        {field("phone", "Teléfono", { type: "tel", maxLength: 30 })}
        <div className="sm:col-span-2">{field("address", "Dirección", { maxLength: 500 })}</div>
        <div className="grid content-start gap-1.5">
          <Label htmlFor={`${ids}-categoria`}>Categoría por defecto</Label>
          <Select
            value={form.default_category_id || NONE}
            onValueChange={(v) => set("default_category_id", v === NONE ? "" : v)}
            disabled={readOnly || pending}
          >
            <SelectTrigger id={`${ids}-categoria`} className="w-full">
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
          <p className="text-xs text-muted-foreground">
            Se aplica al confirmar sus facturas si no eliges otra.
          </p>
        </div>
        <div className="grid content-start gap-1.5 sm:col-span-2">
          <Label htmlFor={`${ids}-notas`}>Notas</Label>
          <Textarea
            id={`${ids}-notas`}
            value={form.notes}
            onChange={(e) => set("notes", e.target.value)}
            disabled={readOnly || pending}
            maxLength={2000}
            rows={3}
            aria-invalid={errors.notes ? true : undefined}
          />
          {errors.notes ? <p className="text-xs text-destructive">{errors.notes}</p> : null}
        </div>
      </div>
      {!readOnly ? (
        <div className="flex items-center justify-end gap-3">
          {current && dirty ? (
            <p className="text-xs text-muted-foreground" aria-live="polite">
              Hay cambios sin guardar.
            </p>
          ) : null}
          <Button type="submit" disabled={pending || (current !== undefined && !dirty)}>
            {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
            {current ? "Guardar cambios" : "Crear proveedor"}
          </Button>
        </div>
      ) : null}
    </form>
  );
}
