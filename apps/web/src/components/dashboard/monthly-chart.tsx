"use client";

import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { type ChartConfig, ChartContainer, ChartTooltip } from "@/components/ui/chart";
import { monthLabel } from "@/lib/dashboard/query";
import { formatMoney } from "@/lib/format";

type Point = { month: string; total: string; count: number };

const config = {
  value: { label: "Gasto confirmado", color: "var(--chart-1)" },
} satisfies ChartConfig;

const compact = new Intl.NumberFormat("es-ES", {
  notation: "compact",
  maximumFractionDigits: 1,
});

/**
 * Evolución mensual del gasto confirmado (una sola serie, un solo color).
 * El valor numérico solo sirve para dibujar la barra: lo que se lee (tooltip y
 * tabla) es el importe exacto que envía el API como texto.
 */
export function MonthlyChart({ points }: { points: Point[] }) {
  const data = points.map((p) => ({ ...p, value: Number(p.total), label: monthLabel(p.month) }));
  return (
    <ChartContainer config={config} className="aspect-auto h-64 w-full">
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid vertical={false} strokeOpacity={0.6} />
        <XAxis
          dataKey="label"
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          minTickGap={12}
          fontSize={12}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          width={56}
          fontSize={12}
          tickFormatter={(v: number) => `${compact.format(v)} €`}
        />
        <ChartTooltip
          cursor={{ fill: "var(--muted)", opacity: 0.6 }}
          content={({ active, payload }) => {
            const point = payload?.[0]?.payload as (Point & { label: string }) | undefined;
            if (!active || !point) return null;
            return (
              <div className="grid gap-0.5 rounded-lg border bg-background px-2.5 py-1.5 text-xs shadow-md">
                <p className="font-medium capitalize">{monthLabel(point.month, "long")}</p>
                <p className="tabular-nums">{formatMoney(point.total)}</p>
                <p className="text-muted-foreground">
                  {point.count === 1 ? "1 factura" : `${point.count} facturas`}
                </p>
              </div>
            );
          }}
        />
        <Bar dataKey="value" fill="var(--color-value)" radius={[4, 4, 0, 0]} maxBarSize={28} />
      </BarChart>
    </ChartContainer>
  );
}
