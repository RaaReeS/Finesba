import { cn } from "@/lib/utils";

const STYLES = {
  paid: { label: "Pagada", className: "bg-success/12 text-success" },
  pending: { label: "Pendiente", className: "bg-muted text-muted-foreground" },
  overdue: { label: "Vencida", className: "bg-destructive/10 text-destructive" },
} as const;

export function PaymentBadge({ status }: { status: keyof typeof STYLES }) {
  const { label, className } = STYLES[status];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        className,
      )}
    >
      {label}
    </span>
  );
}

export function CategoryDot({ color }: { color: string | null }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-2.5 shrink-0 rounded-full ring-1 ring-black/10"
      style={{ backgroundColor: color ?? "var(--muted-foreground)" }}
    />
  );
}
