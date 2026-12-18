import Link from "next/link";

import { CategoryDot } from "@/components/invoices/payment-badge";
import { cn } from "@/lib/utils";

export type BarRow = {
  key: string;
  label: string;
  /** Texto que se lee (importe exacto o recuento). */
  value: string;
  /** Solo para la longitud de la barra. */
  magnitude: number;
  detail?: string;
  href?: string;
  dot?: string | null;
  muted?: boolean; // «Resto…»: misma barra, etiqueta secundaria
};

/**
 * Ranking en barras horizontales: una sola serie y un solo color, con el valor
 * escrito al lado (se lee sin ratón y sirve de tabla).
 */
export function BarList({ rows, label }: { rows: BarRow[]; label: string }) {
  const max = Math.max(...rows.map((r) => r.magnitude), 0);
  return (
    <ul className="grid gap-3" aria-label={label}>
      {rows.map((row) => {
        const width =
          max > 0 ? Math.max((row.magnitude / max) * 100, row.magnitude > 0 ? 1.5 : 0) : 0;
        const name = (
          <span
            className={cn(
              "flex min-w-0 items-center gap-1.5",
              row.muted && "text-muted-foreground",
            )}
          >
            {row.dot !== undefined ? <CategoryDot color={row.dot} /> : null}
            <span className="truncate">{row.label}</span>
          </span>
        );
        return (
          <li key={row.key} className="grid gap-1">
            <div className="flex items-baseline justify-between gap-3 text-sm">
              {row.href ? (
                <Link href={row.href} className="min-w-0 underline-offset-4 hover:underline">
                  {name}
                </Link>
              ) : (
                name
              )}
              <span className="shrink-0 font-medium tabular-nums">
                {row.value}
                {row.detail ? (
                  <span className="ml-1.5 font-normal text-muted-foreground">{row.detail}</span>
                ) : null}
              </span>
            </div>
            <div className="h-2 rounded-full bg-muted" aria-hidden="true">
              <div className="h-2 rounded-full bg-chart-1" style={{ width: `${width}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
