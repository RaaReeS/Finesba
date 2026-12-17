import { CircleAlert, CircleCheck, Clock, Eye, LoaderCircle } from "lucide-react";

import { cn } from "@/lib/utils";
import { type InvoiceStatus, STATUS_LABELS } from "@/lib/documents/rules";

const STYLES: Record<InvoiceStatus, { className: string; icon: typeof Clock }> = {
  pending_processing: { className: "bg-muted text-muted-foreground", icon: Clock },
  processing: { className: "bg-primary/10 text-primary", icon: LoaderCircle },
  failed: { className: "bg-destructive/10 text-destructive", icon: CircleAlert },
  needs_review: { className: "bg-warning/15 text-foreground", icon: Eye },
  validated: { className: "bg-success/12 text-success", icon: CircleCheck },
};

export function StatusBadge({ status }: { status: InvoiceStatus | null }) {
  if (!status) return <span className="text-muted-foreground">—</span>;
  const { className, icon: Icon } = STYLES[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        className,
      )}
    >
      <Icon className="size-3.5" aria-hidden="true" />
      {STATUS_LABELS[status]}
    </span>
  );
}
