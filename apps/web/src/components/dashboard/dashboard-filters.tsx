"use client";

import { LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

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
import {
  DASHBOARD_STATUS_OPTIONS,
  type DashboardState,
  dashboardHref,
  hasDashboardFilters,
  PERIOD_OPTIONS,
} from "@/lib/dashboard/query";

const ALL = "__todos__";

type Props = {
  state: DashboardState;
  suppliers: { id: string; name: string }[];
  categories: { id: string; name: string; color: string | null }[];
};

/** Filtros en una fila sobre las gráficas. Cada cambio actualiza la URL. */
export function DashboardFilters({ state, suppliers, categories }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [range, setRange] = useState({ desde: state.desde, hasta: state.hasta });

  function go(changes: Partial<DashboardState>) {
    startTransition(() => router.replace(dashboardHref(state, changes), { scroll: false }));
  }

  return (
    <div className="grid gap-3" aria-busy={pending}>
      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={state.periodo}
          onValueChange={(v) => go({ periodo: v as DashboardState["periodo"] })}
        >
          <SelectTrigger className="w-auto min-w-44" aria-label="Periodo">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {PERIOD_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={state.proveedor || ALL}
          onValueChange={(v) => go({ proveedor: v === ALL ? "" : v })}
        >
          <SelectTrigger className="w-auto max-w-64 min-w-40" aria-label="Proveedor">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los proveedores</SelectItem>
            {suppliers.map((s) => (
              <SelectItem key={s.id} value={s.id}>
                {s.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={state.categoria || ALL}
          onValueChange={(v) => go({ categoria: v === ALL ? "" : v })}
        >
          <SelectTrigger className="w-auto min-w-40" aria-label="Categoría">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todas las categorías</SelectItem>
            <SelectItem value="ninguna">Sin categoría</SelectItem>
            {categories.map((c) => (
              <SelectItem key={c.id} value={c.id}>
                <CategoryDot color={c.color} />
                {c.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select
          value={state.estado || ALL}
          onValueChange={(v) => go({ estado: v === ALL ? "" : (v as DashboardState["estado"]) })}
        >
          <SelectTrigger className="w-auto min-w-40" aria-label="Estado">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todos los estados</SelectItem>
            {DASHBOARD_STATUS_OPTIONS.map((o) => (
              <SelectItem key={o.value} value={o.value}>
                {o.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {hasDashboardFilters(state) ? (
          <Link
            href="/panel"
            className="px-1 text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
          >
            Quitar filtros
          </Link>
        ) : null}
        {pending ? (
          <LoaderCircle
            className="size-4 animate-spin text-muted-foreground"
            aria-label="Actualizando el panel"
          />
        ) : null}
      </div>
      {state.periodo === "personalizado" ? (
        <form
          className="flex flex-wrap items-end gap-2"
          aria-label="Periodo personalizado"
          onSubmit={(e) => {
            e.preventDefault();
            go(range);
          }}
        >
          <div className="grid gap-1">
            <Label htmlFor="panel-desde" className="text-xs text-muted-foreground">
              Desde
            </Label>
            <Input
              id="panel-desde"
              type="date"
              value={range.desde}
              max={range.hasta || undefined}
              onChange={(e) => setRange((r) => ({ ...r, desde: e.target.value }))}
              className="w-40"
            />
          </div>
          <div className="grid gap-1">
            <Label htmlFor="panel-hasta" className="text-xs text-muted-foreground">
              Hasta
            </Label>
            <Input
              id="panel-hasta"
              type="date"
              value={range.hasta}
              min={range.desde || undefined}
              onChange={(e) => setRange((r) => ({ ...r, hasta: e.target.value }))}
              className="w-40"
            />
          </div>
          <Button type="submit" variant="outline">
            Aplicar
          </Button>
        </form>
      ) : null}
    </div>
  );
}
