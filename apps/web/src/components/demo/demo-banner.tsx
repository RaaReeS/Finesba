import { FlaskConical } from "lucide-react";

const fmt = new Intl.DateTimeFormat("es-ES", {
  day: "numeric",
  month: "long",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Madrid",
});

/** Aviso fijo en las cuentas demo: datos ficticios que se borrarán. */
export function DemoBanner({ expiresAt }: { expiresAt: string | null }) {
  return (
    <div
      role="note"
      aria-label="Modo demostración"
      className="flex items-start gap-2 border-b border-warning/40 bg-warning/10 px-4 py-2 text-sm sm:px-6"
    >
      <FlaskConical className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <p>
        <strong className="font-medium">Modo demostración.</strong> Todos los datos son ficticios
        (empresas, facturas e importes inventados) y se borrarán
        {expiresAt ? ` el ${fmt.format(new Date(expiresAt))}` : " en unas horas"}. No subas
        documentos reales.
      </p>
    </div>
  );
}
