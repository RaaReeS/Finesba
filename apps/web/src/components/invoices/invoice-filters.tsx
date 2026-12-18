"use client";

import { LoaderCircle, Search, SlidersHorizontal, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import { CategoryDot } from "@/components/invoices/payment-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  activeFilterCount,
  type ListState,
  listHref,
  PAYMENT_OPTIONS,
  SORT_OPTIONS,
  STATUS_OPTIONS,
} from "@/lib/invoices/query";

const ALL = "__todas__";
const SEARCH_DELAY_MS = 350;

type Props = {
  state: ListState;
  categories: { id: string; name: string; color: string | null }[];
  tags: { tag: string; count: number }[];
  supplierName: string | null;
};

/**
 * Barra de búsqueda y filtros. Cada cambio actualiza la URL (sin recargar la
 * página); el servidor vuelve a pedir el listado con esos filtros.
 */
export function InvoiceFilters({ state, categories, tags, supplierName }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [query, setQuery] = useState(state.q);
  // Última búsqueda enviada a la URL y última búsqueda recibida de ella.
  const [pushed, setPushed] = useState(state.q);
  const [received, setReceived] = useState(state.q);
  if (state.q !== received) {
    // La URL ha cambiado desde fuera (p. ej. «Limpiar filtros» o «Atrás»): se refleja
    // en el campo, salvo que sea la búsqueda que acabamos de enviar nosotros.
    setReceived(state.q);
    if (state.q !== pushed) {
      setQuery(state.q);
      setPushed(state.q);
    }
  }

  function go(changes: Partial<ListState>) {
    startTransition(() => {
      router.replace(listHref(state, { ...changes, pagina: 1 }), { scroll: false });
    });
  }

  // Búsqueda al dejar de escribir.
  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed === pushed) return;
    const timer = window.setTimeout(() => {
      setPushed(trimmed);
      startTransition(() => {
        router.replace(listHref(state, { q: trimmed, pagina: 1 }), { scroll: false });
      });
    }, SEARCH_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [query, pushed, router, state]);

  const extraFilters = [state.etiqueta, state.desde, state.hasta, state.min, state.max].filter(
    Boolean,
  ).length;
  const active = activeFilterCount(state);

  return (
    <div className="grid gap-3" aria-busy={pending}>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Buscar por proveedor, número o NIF"
            aria-label="Buscar facturas"
            className="pl-8"
            maxLength={100}
          />
        </div>
        <FilterSelect
          label="Estado"
          value={state.estado}
          onChange={(v) => go({ estado: v as ListState["estado"] })}
          allLabel="Todos los estados"
          options={STATUS_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
        />
        <FilterSelect
          label="Pago"
          value={state.pago}
          onChange={(v) => go({ pago: v as ListState["pago"] })}
          allLabel="Cualquier pago"
          options={PAYMENT_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
        />
        <FilterSelect
          label="Categoría"
          value={state.categoria}
          onChange={(v) => go({ categoria: v })}
          allLabel="Todas las categorías"
          options={[
            { value: "ninguna", label: "Sin categoría" },
            ...categories.map((c) => ({
              value: c.id,
              label: c.name,
              prefix: <CategoryDot color={c.color} />,
            })),
          ]}
        />
        <MoreFilters state={state} tags={tags} count={extraFilters} onApply={go} />
        <Select value={state.orden} onValueChange={(v) => go({ orden: v as ListState["orden"] })}>
          <SelectTrigger className="w-auto min-w-44" aria-label="Ordenar">
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="end">
            {SORT_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {pending ? (
          <LoaderCircle
            className="size-4 animate-spin text-muted-foreground"
            aria-label="Actualizando el listado"
          />
        ) : null}
      </div>
      {active > 0 ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          {supplierName ? (
            <span className="inline-flex items-center gap-1 rounded-full border bg-card py-0.5 pr-1 pl-2.5 text-xs">
              Proveedor: <span className="font-medium">{supplierName}</span>
              <Button
                variant="ghost"
                size="icon-xs"
                className="rounded-full"
                onClick={() => go({ proveedor: "" })}
                aria-label="Quitar el filtro de proveedor"
              >
                <X aria-hidden="true" />
              </Button>
            </span>
          ) : null}
          <Link
            href="/facturas"
            className="text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
          >
            Limpiar filtros
          </Link>
        </div>
      ) : null}
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  allLabel,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  allLabel: string;
  options: { value: string; label: string; prefix?: React.ReactNode }[];
}) {
  return (
    <Select value={value || ALL} onValueChange={(v) => onChange(v === ALL ? "" : v)}>
      <SelectTrigger className="w-auto min-w-36" aria-label={label}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{allLabel}</SelectItem>
        {options.map((o) => (
          <SelectItem key={o.value} value={o.value}>
            {o.prefix}
            {o.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function MoreFilters({
  state,
  tags,
  count,
  onApply,
}: {
  state: ListState;
  tags: { tag: string; count: number }[];
  count: number;
  onApply: (changes: Partial<ListState>) => void;
}) {
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState({
    etiqueta: state.etiqueta,
    desde: state.desde,
    hasta: state.hasta,
    min: state.min,
    max: state.max,
  });

  function apply(event: React.FormEvent) {
    event.preventDefault();
    onApply({
      ...values,
      etiqueta: values.etiqueta.trim(),
      min: values.min.trim(),
      max: values.max.trim(),
    });
    setOpen(false);
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        if (next) {
          setValues({
            etiqueta: state.etiqueta,
            desde: state.desde,
            hasta: state.hasta,
            min: state.min,
            max: state.max,
          });
        }
        setOpen(next);
      }}
    >
      <PopoverTrigger asChild>
        <Button variant="outline" className="gap-1.5">
          <SlidersHorizontal aria-hidden="true" />
          Más filtros
          {count > 0 ? (
            <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground">
              {count}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-80">
        <form className="grid gap-4" onSubmit={apply} aria-label="Más filtros">
          <div className="grid gap-1.5">
            <Label htmlFor="filtro-etiqueta">Etiqueta</Label>
            <Input
              id="filtro-etiqueta"
              list="etiquetas-usadas"
              value={values.etiqueta}
              onChange={(e) => setValues({ ...values, etiqueta: e.target.value })}
              maxLength={30}
              autoComplete="off"
            />
            <datalist id="etiquetas-usadas">
              {tags.map((t) => (
                <option key={t.tag} value={t.tag} />
              ))}
            </datalist>
          </div>
          <fieldset className="grid gap-1.5">
            <legend className="mb-1.5 text-sm font-medium">Fecha de emisión</legend>
            <div className="grid grid-cols-2 gap-2">
              <div className="grid gap-1">
                <Label htmlFor="filtro-desde" className="text-xs text-muted-foreground">
                  Desde
                </Label>
                <Input
                  id="filtro-desde"
                  type="date"
                  value={values.desde}
                  onChange={(e) => setValues({ ...values, desde: e.target.value })}
                />
              </div>
              <div className="grid gap-1">
                <Label htmlFor="filtro-hasta" className="text-xs text-muted-foreground">
                  Hasta
                </Label>
                <Input
                  id="filtro-hasta"
                  type="date"
                  value={values.hasta}
                  onChange={(e) => setValues({ ...values, hasta: e.target.value })}
                />
              </div>
            </div>
          </fieldset>
          <fieldset className="grid gap-1.5">
            <legend className="mb-1.5 text-sm font-medium">Total (€)</legend>
            <div className="grid grid-cols-2 gap-2">
              <div className="grid gap-1">
                <Label htmlFor="filtro-min" className="text-xs text-muted-foreground">
                  Desde
                </Label>
                <Input
                  id="filtro-min"
                  inputMode="decimal"
                  placeholder="0,00"
                  value={values.min}
                  onChange={(e) => setValues({ ...values, min: e.target.value })}
                />
              </div>
              <div className="grid gap-1">
                <Label htmlFor="filtro-max" className="text-xs text-muted-foreground">
                  Hasta
                </Label>
                <Input
                  id="filtro-max"
                  inputMode="decimal"
                  placeholder="1.000,00"
                  value={values.max}
                  onChange={(e) => setValues({ ...values, max: e.target.value })}
                />
              </div>
            </div>
          </fieldset>
          <div className="flex justify-between gap-2">
            <Button
              type="button"
              variant="ghost"
              onClick={() => setValues({ etiqueta: "", desde: "", hasta: "", min: "", max: "" })}
            >
              Vaciar
            </Button>
            <Button type="submit">Aplicar</Button>
          </div>
        </form>
      </PopoverContent>
    </Popover>
  );
}
