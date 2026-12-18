import {
  ArrowRight,
  Building2,
  CalendarClock,
  CircleAlert,
  CircleCheck,
  Clock,
  Eye,
  FileCheck2,
  FileText,
  Receipt,
  SearchX,
  Timer,
  Upload,
  Wallet,
} from "lucide-react";
import type { Metadata } from "next";
import { io } from "next/cache";
import Link from "next/link";
import { Suspense } from "react";

import { EmptyState } from "@/components/app/empty-state";
import { PageHeader } from "@/components/app/page-header";
import { BarList, type BarRow } from "@/components/dashboard/bar-list";
import { ComparisonBars } from "@/components/dashboard/comparison-bars";
import { DashboardFilters } from "@/components/dashboard/dashboard-filters";
import { MonthlyChart } from "@/components/dashboard/monthly-chart";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { listSuppliers } from "@/lib/api/catalog";
import { ApiError } from "@/lib/api/client";
import { type Dashboard, getDashboard } from "@/lib/api/dashboard";
import { getInvoiceCounts, listCategories } from "@/lib/api/invoices";
import { getMe } from "@/lib/api/me";
import { todayInSpain } from "@/lib/dates";
import {
  type DashboardState,
  monthLabel,
  parseDashboardState,
  periodRange,
} from "@/lib/dashboard/query";
import { STATUS_LABELS } from "@/lib/documents/rules";
import { formatDate, formatMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Panel" };

export default function PanelPage({ searchParams }: PageProps<"/panel">) {
  return (
    <div className="grid grid-cols-1 gap-8">
      <Suspense fallback={<Skeleton className="h-14 w-72" />}>
        <Greeting />
      </Suspense>
      <Suspense fallback={<PanelSkeleton />}>
        <Overview searchParams={searchParams} />
      </Suspense>
    </div>
  );
}

async function Greeting() {
  const me = await getMe();
  const firstName = me.profile.full_name?.split(" ")[0];
  return (
    <PageHeader
      title={firstName ? `Hola, ${firstName}` : "Hola"}
      description="Resumen de tus facturas con los datos que has confirmado."
    />
  );
}

async function Overview({ searchParams }: Pick<PageProps<"/panel">, "searchParams">) {
  const state = parseDashboardState(await searchParams);
  await io(); // la fecha de hoy se lee en cada petición, no al prerenderizar
  const range = periodRange(state, todayInSpain());
  const [counts, data, categories, suppliers] = await Promise.all([
    getInvoiceCounts(),
    getDashboard({
      date_from: range.from,
      date_to: range.to,
      supplier_id: state.proveedor || undefined,
      category: state.categoria === "ninguna" ? "none" : state.categoria || undefined,
      status: state.estado || undefined,
    }).catch((error: unknown) => {
      // Un periodo imposible escrito a mano (desde > hasta, más de 5 años) no rompe el panel.
      if (error instanceof ApiError && error.status === 422) return null;
      throw error;
    }),
    listCategories(),
    listSuppliers({ sort: "name", order: "asc", limit: 100, offset: 0 }),
  ]);

  const everything =
    counts.pending_processing +
    counts.processing +
    counts.failed +
    counts.needs_review +
    counts.validated;
  if (everything === 0) {
    return (
      <EmptyState
        icon={FileText}
        title="Todavía no has subido facturas"
        description="Sube tus facturas: Finesba leerá sus datos y podrás revisarlos y confirmarlos. Las facturas confirmadas alimentarán este panel."
        action={
          <Button asChild>
            <Link href="/facturas/subir">
              <Upload aria-hidden="true" />
              Subir facturas
            </Link>
          </Button>
        }
      />
    );
  }

  return (
    <div className="grid grid-cols-1 gap-6">
      {counts.next_review_id ? (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border bg-card p-5">
          <div>
            <p className="font-medium">
              {counts.needs_review === 1
                ? "Tienes 1 factura pendiente de revisión"
                : `Tienes ${counts.needs_review} facturas pendientes de revisión`}
            </p>
            <p className="mt-1 text-sm text-muted-foreground">
              Compara los datos leídos con el documento y confírmalos para que cuenten aquí.
            </p>
          </div>
          <Button asChild>
            <Link href={`/facturas/${counts.next_review_id}/revisar`}>
              Empezar a revisar
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        </div>
      ) : null}

      <DashboardFilters
        key={`${state.desde}|${state.hasta}`}
        state={state}
        suppliers={suppliers.items.map((s) => ({ id: s.id, name: s.name }))}
        categories={categories}
      />

      {data === null ? (
        <p
          role="alert"
          className="rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm"
        >
          El periodo no es válido: la fecha inicial debe ser anterior a la final y abarcar como
          máximo 5 años.
        </p>
      ) : data.total_invoices === 0 ? (
        <EmptyState
          icon={SearchX}
          title="No hay facturas con estos filtros"
          description="Prueba con otro periodo o quita algún filtro."
          action={
            <Button asChild variant="outline">
              <Link href="/panel">Quitar filtros</Link>
            </Button>
          }
        />
      ) : (
        <DashboardBody data={data} state={state} />
      )}
    </div>
  );
}

function DashboardBody({ data, state }: { data: Dashboard; state: DashboardState }) {
  const k = data.kpis;
  const nonValidatedOnly = state.estado !== "" && state.estado !== "validated";
  return (
    <>
      <div className="grid gap-1 text-sm text-muted-foreground">
        <p>
          Del {formatDate(data.period.date_from)} al {formatDate(data.period.date_to)}. Los importes
          solo cuentan facturas <strong className="font-medium">confirmadas</strong> y en euros, por
          fecha de emisión.
        </p>
        {data.other_currencies > 0 ? (
          <p>
            {data.other_currencies === 1
              ? "1 factura confirmada en otra moneda no se suma a los importes."
              : `${data.other_currencies} facturas confirmadas en otras monedas no se suman a los importes.`}
          </p>
        ) : null}
        {nonValidatedOnly && state.estado !== "" ? (
          <p>
            Con el filtro de estado «{STATUS_LABELS[state.estado]}» no hay importes: solo cuentan
            las facturas confirmadas.
          </p>
        ) : null}
      </div>

      <section aria-labelledby="titulo-indicadores" className="grid gap-3">
        <h2 id="titulo-indicadores" className="sr-only">
          Indicadores
        </h2>
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Kpi
            icon={Wallet}
            label="Gasto de este mes"
            value={formatMoney(k.month.total)}
            detail={`${capitalize(monthLabel(k.month.month, "long"))} · mes anterior: ${formatMoney(k.month.previous_total)}`}
          />
          <Kpi
            icon={Receipt}
            label="Gasto en el periodo"
            value={formatMoney(k.spend)}
            detail={
              k.validated === 1 ? "1 factura confirmada" : `${k.validated} facturas confirmadas`
            }
          />
          <Kpi
            icon={FileCheck2}
            label="Facturas procesadas"
            value={String(k.processed)}
            detail="Leídas por Finesba: confirmadas, por revisar o ilegibles"
          />
          <Kpi
            icon={Eye}
            label="Pendientes de revisión"
            value={String(k.pending_review)}
            href={k.pending_review > 0 ? "/facturas?estado=needs_review" : undefined}
          />
          <Kpi
            icon={Clock}
            label="Pendientes de pago"
            value={String(k.pending_payment.count)}
            detail={formatMoney(k.pending_payment.amount)}
            href={k.pending_payment.count > 0 ? "/facturas?pago=pending" : undefined}
          />
          <Kpi
            icon={CircleAlert}
            label="Vencidas sin pagar"
            value={String(k.overdue.count)}
            detail={formatMoney(k.overdue.amount)}
            href={k.overdue.count > 0 ? "/facturas?pago=overdue" : undefined}
            tone={k.overdue.count > 0 ? "critical" : undefined}
          />
          <Kpi
            icon={CircleCheck}
            label="Pagadas"
            value={String(k.paid.count)}
            detail={formatMoney(k.paid.amount)}
            href={k.paid.count > 0 ? "/facturas?pago=paid" : undefined}
          />
          <Kpi
            icon={Receipt}
            label="IVA soportado"
            value={formatMoney(k.vat)}
            detail={
              k.igic !== "0.00" ? `IGIC: ${formatMoney(k.igic)}` : "Registrado en las facturas"
            }
          />
          <Kpi
            icon={Building2}
            label="Proveedores"
            value={String(k.suppliers_active)}
            detail={`Con facturas en el periodo · ${k.suppliers_total} en total`}
            href="/proveedores"
          />
          <li className="rounded-xl border bg-card p-4 sm:col-span-2 xl:col-span-3">
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Timer className="size-4" aria-hidden="true" />
              Ahorro de tiempo estimado
            </div>
            <p className="mt-2 text-2xl font-semibold tabular-nums">
              {k.time_saved.minutes > 0 ? `≈ ${formatMinutes(k.time_saved.minutes)}` : "—"}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {k.time_saved.fields_kept === 1
                ? "1 dato leído automáticamente"
                : `${k.time_saved.fields_kept} datos leídos automáticamente`}{" "}
              y confirmados sin cambios × {k.time_saved.seconds_per_field} s por dato.
            </p>
            <details className="mt-2 text-xs text-muted-foreground">
              <summary className="cursor-pointer font-medium text-foreground">
                ¿Cómo se calcula?
              </summary>
              <p className="mt-1.5 max-w-prose">
                En cada factura confirmada del periodo contamos los datos que Finesba leyó del
                documento (proveedor, NIF, número, fechas, importes…) y que confirmaste sin
                corregir. Suponemos {k.time_saved.seconds_per_field} segundos por dato para
                teclearlo y comprobarlo a mano. Es una estimación con ese supuesto, no una medición
                de tu tiempo, y no descuenta el tiempo que dedicas a revisar.
              </p>
            </details>
          </li>
        </ul>
      </section>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ChartCard
          title="Evolución mensual del gasto"
          description="Facturas confirmadas en euros, por mes de emisión."
          className="xl:col-span-2"
        >
          <MonthlyChart points={data.monthly} />
          <details className="text-sm">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Ver los datos en una tabla
            </summary>
            <table className="mt-3 w-full text-sm">
              <caption className="sr-only">Gasto confirmado por mes</caption>
              <thead className="text-left text-muted-foreground">
                <tr>
                  <th scope="col" className="py-1 font-normal">
                    Mes
                  </th>
                  <th scope="col" className="py-1 text-right font-normal">
                    Facturas
                  </th>
                  <th scope="col" className="py-1 text-right font-normal">
                    Gasto
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.monthly.map((m) => (
                  <tr key={m.month} className="border-t">
                    <th scope="row" className="py-1 text-left font-normal capitalize">
                      {monthLabel(m.month, "long")}
                    </th>
                    <td className="py-1 text-right tabular-nums">{m.count}</td>
                    <td className="py-1 text-right tabular-nums">{formatMoney(m.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </ChartCard>

        <ChartCard title="Gasto por categoría" description="Confirmadas en euros, en el periodo.">
          {data.by_category.length === 0 ? (
            <NoSpend />
          ) : (
            <BarList
              label="Gasto por categoría"
              rows={data.by_category.map((c): BarRow => ({
                key: c.id ?? `${c.name}-${c.other}`,
                label: c.name,
                value: formatMoney(c.total),
                magnitude: Number(c.total),
                detail: c.count === 1 ? "1 fact." : `${c.count} fact.`,
                dot: c.other ? undefined : (c.color ?? null),
                muted: c.other,
                href: c.other
                  ? undefined
                  : `/facturas?estado=validated&categoria=${c.id ?? "ninguna"}`,
              }))}
            />
          )}
        </ChartCard>

        <ChartCard title="Gasto por proveedor" description="Los que más suman en el periodo.">
          {data.by_supplier.length === 0 ? (
            <NoSpend />
          ) : (
            <BarList
              label="Gasto por proveedor"
              rows={data.by_supplier.map((s): BarRow => ({
                key: s.id ?? `${s.name}-${s.other}`,
                label: s.name,
                value: formatMoney(s.total),
                magnitude: Number(s.total),
                detail: s.count === 1 ? "1 fact." : `${s.count} fact.`,
                muted: s.other,
                href: s.id && !s.other ? `/proveedores/${s.id}` : undefined,
              }))}
            />
          )}
        </ChartCard>

        <ChartCard
          title={`${capitalize(monthLabel(data.comparison.month, "long"))} frente al mes anterior`}
          description={`Último mes del periodo, por categoría. Total: ${formatMoney(data.comparison.current_total)} frente a ${formatMoney(data.comparison.previous_total)}.`}
        >
          {data.comparison.rows.length === 0 ? (
            <NoSpend />
          ) : (
            <ComparisonBars
              rows={data.comparison.rows}
              month={data.comparison.month}
              previousMonth={data.comparison.previous_month}
            />
          )}
        </ChartCard>

        <ChartCard
          title="Estado de las facturas"
          description="Todas las del periodo, por fecha de emisión o, si no la tienen, de subida."
        >
          <BarList
            label="Facturas por estado"
            rows={data.statuses.map((s): BarRow => ({
              key: s.status,
              label: STATUS_LABELS[s.status],
              value: String(s.count),
              magnitude: s.count,
              href: s.count > 0 ? `/facturas?estado=${s.status}` : undefined,
            }))}
          />
        </ChartCard>
      </div>

      <section
        aria-labelledby="titulo-vencimientos"
        className="grid gap-3 rounded-xl border bg-card p-4 sm:p-6"
      >
        <div>
          <h2 id="titulo-vencimientos" className="font-semibold">
            Próximos vencimientos
          </h2>
          <p className="text-sm text-muted-foreground">
            Facturas confirmadas sin pagar que vencen en los próximos 30 días o ya vencidas. No
            depende del periodo.
          </p>
        </div>
        {data.upcoming.length === 0 ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <CalendarClock className="size-4" aria-hidden="true" />
            No hay vencimientos pendientes en los próximos 30 días.
          </p>
        ) : (
          <ul className="divide-y" aria-label="Próximos vencimientos">
            {data.upcoming.map((u) => (
              <li key={u.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                <div className="min-w-0 flex-1">
                  <Link
                    href={`/facturas/${u.id}/revisar`}
                    className="block truncate font-medium underline-offset-4 hover:underline"
                  >
                    {u.supplier_name ?? "Factura sin proveedor"}
                  </Link>
                  <p className="text-xs text-muted-foreground">
                    {u.invoice_number ? `Nº ${u.invoice_number}` : "Sin número"}
                  </p>
                </div>
                <span
                  className={cn(
                    "inline-flex items-center gap-1 text-sm tabular-nums",
                    u.overdue ? "text-destructive" : "text-muted-foreground",
                  )}
                >
                  {u.overdue ? <CircleAlert className="size-4" aria-hidden="true" /> : null}
                  {u.overdue ? "Vencida el " : "Vence el "}
                  {formatDate(u.due_date)}
                </span>
                <span className="w-28 text-right font-medium tabular-nums">
                  {formatMoney(u.total, u.currency)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

function Kpi({
  icon: Icon,
  label,
  value,
  detail,
  href,
  tone,
}: {
  icon: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  label: string;
  value: string;
  detail?: string;
  href?: string;
  tone?: "critical";
}) {
  const body = (
    <>
      <span
        className={cn(
          "flex items-center gap-2 text-sm text-muted-foreground",
          tone === "critical" && "text-destructive",
        )}
      >
        <Icon className="size-4" aria-hidden />
        {label}
      </span>
      <span className="mt-2 block text-2xl font-semibold tabular-nums">{value}</span>
      {detail ? <span className="mt-1 block text-xs text-muted-foreground">{detail}</span> : null}
    </>
  );
  return (
    <li>
      {href ? (
        <Link
          href={href}
          className="block h-full rounded-xl border bg-card p-4 transition-colors hover:bg-accent/50 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          {body}
        </Link>
      ) : (
        <div className="h-full rounded-xl border bg-card p-4">{body}</div>
      )}
    </li>
  );
}

function ChartCard({
  title,
  description,
  className,
  children,
}: {
  title: string;
  description: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      className={cn("grid content-start gap-4 rounded-xl border bg-card p-4 sm:p-6", className)}
    >
      <div>
        <h2 className="font-semibold">{title}</h2>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      {children}
    </section>
  );
}

function NoSpend() {
  return (
    <p className="py-6 text-center text-sm text-muted-foreground">
      No hay gasto confirmado con estos filtros.
    </p>
  );
}

function capitalize(text: string) {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function formatMinutes(minutes: number) {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

function PanelSkeleton() {
  return (
    <div className="grid gap-6" aria-busy="true">
      <span className="sr-only">Cargando el panel…</span>
      <Skeleton className="h-9 w-full max-w-2xl" />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 8 }, (_, i) => (
          <Skeleton key={i} className="h-28 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-80 rounded-xl" />
    </div>
  );
}
