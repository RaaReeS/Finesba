import { monthLabel } from "@/lib/dashboard/query";
import { formatMoney } from "@/lib/format";

type Row = { id: string | null; name: string; current: string; previous: string };

/**
 * Dos meses por categoría: dos pasos del mismo azul (anterior claro, actual
 * oscuro), validados como rampa ordinal en claro y en oscuro. Cada barra lleva su
 * importe escrito: el color nunca es la única pista.
 */
export function ComparisonBars({
  rows,
  month,
  previousMonth,
}: {
  rows: Row[];
  month: string;
  previousMonth: string;
}) {
  const max = Math.max(...rows.flatMap((r) => [Number(r.current), Number(r.previous)]), 0);
  const width = (v: string) =>
    max > 0 ? Math.max((Number(v) / max) * 100, Number(v) > 0 ? 1.5 : 0) : 0;
  const current = monthLabel(month, "long");
  const previous = monthLabel(previousMonth, "long");
  return (
    <div className="grid gap-4">
      <ul className="flex flex-wrap gap-4 text-xs text-muted-foreground" aria-label="Leyenda">
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm bg-chart-previous" aria-hidden="true" />
          {previous}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-sm bg-chart-1" aria-hidden="true" />
          {current}
        </li>
      </ul>
      <ul className="grid gap-3.5" aria-label={`Gasto por categoría: ${previous} y ${current}`}>
        {rows.map((row) => (
          <li key={row.id ?? row.name} className="grid gap-1">
            <p className="truncate text-sm">{row.name}</p>
            <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1">
              <div className="h-2 rounded-full bg-muted" aria-hidden="true">
                <div
                  className="h-2 rounded-full bg-chart-previous"
                  style={{ width: `${width(row.previous)}%` }}
                />
              </div>
              <span className="text-xs text-muted-foreground tabular-nums">
                <span className="sr-only">{previous}: </span>
                {formatMoney(row.previous)}
              </span>
              <div className="h-2 rounded-full bg-muted" aria-hidden="true">
                <div
                  className="h-2 rounded-full bg-chart-1"
                  style={{ width: `${width(row.current)}%` }}
                />
              </div>
              <span className="text-xs font-medium tabular-nums">
                <span className="sr-only">{current}: </span>
                {formatMoney(row.current)}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
