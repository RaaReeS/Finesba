import { getInvoiceHistory } from "@/lib/api/invoices";

const dateTime = new Intl.DateTimeFormat("es-ES", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Europe/Madrid",
});

const ACTOR = { you: "Tú", member: "Otro miembro", system: "Finesba" } as const;

/** Historial de cambios (del registro de auditoría). Componente de servidor. */
export async function InvoiceHistory({ id }: { id: string }) {
  const entries = await getInvoiceHistory(id);
  return (
    <section
      aria-labelledby="titulo-historial"
      className="grid gap-3 rounded-xl border bg-card p-4"
    >
      <div>
        <h2 id="titulo-historial" className="text-sm font-semibold">
          Historial
        </h2>
        <p className="text-xs text-muted-foreground">
          Últimos 50 cambios, del más reciente al más antiguo.
        </p>
      </div>
      {entries.length === 0 ? (
        <p className="text-sm text-muted-foreground">Todavía no hay cambios registrados.</p>
      ) : (
        <ol className="grid gap-3 border-l pl-4">
          {entries.map((entry, index) => (
            <li key={`${entry.created_at}-${index}`} className="relative grid gap-0.5">
              <span
                aria-hidden="true"
                className="absolute top-1.5 -left-[1.3rem] size-2 rounded-full bg-border ring-2 ring-card"
              />
              <p className="text-sm">
                <span className="font-medium">{entry.label}</span>
                <span className="text-muted-foreground"> · {ACTOR[entry.actor]}</span>
              </p>
              <p className="text-xs text-muted-foreground">
                <time dateTime={entry.created_at}>
                  {dateTime.format(new Date(entry.created_at))}
                </time>
              </p>
              {entry.details.length > 0 ? (
                <ul className="text-xs text-muted-foreground">
                  {entry.details.map((d) => (
                    <li key={d}>{d}</li>
                  ))}
                </ul>
              ) : null}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
