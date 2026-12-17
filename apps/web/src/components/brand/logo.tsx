import { cn } from "@/lib/utils";

/**
 * Logotipo de Finesba: una hoja de factura con la esquina doblada y tres
 * líneas de datos, la última resaltada en el color de acento (el dato extraído).
 */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      className={cn("size-7", className)}
      aria-hidden="true"
      focusable="false"
    >
      <rect width="32" height="32" rx="8" className="fill-foreground" />
      <path d="M10 8h8.5L23 12.5V24H10z" className="fill-background" />
      <path d="M18.5 8v4.5H23" className="fill-foreground/15" />
      <rect x="12.5" y="15" width="6" height="1.6" rx="0.8" className="fill-foreground/35" />
      <rect x="12.5" y="18" width="8" height="1.6" rx="0.8" className="fill-foreground/35" />
      <rect x="12.5" y="21" width="5" height="1.6" rx="0.8" className="fill-primary" />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <LogoMark />
      <span className="text-lg font-semibold tracking-tight">Finesba</span>
    </span>
  );
}
