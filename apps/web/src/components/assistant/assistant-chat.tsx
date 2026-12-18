"use client";

import { ArrowUp, CircleAlert, FileText, Info, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, useTransition } from "react";

import { askAssistantAction } from "@/app/(app)/actions";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  type AssistantAnswer,
  QUESTION_MAX,
  SUGGESTIONS,
  assistantFallbackNote,
  engineLabel,
} from "@/lib/assistant";
import { formatDate, formatMoney } from "@/lib/format";

type Turn = { id: number; question: string } & (
  { status: "done"; answer: AssistantAnswer } | { status: "error"; message: string }
);

/**
 * Conversación con el asistente. Las preguntas y respuestas solo viven en esta
 * pantalla: no se guardan (el servidor solo registra qué función respondió).
 */
export function AssistantChat() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, startTransition] = useTransition();
  const [asking, setAsking] = useState<string | null>(null);
  const nextId = useRef(0);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [turns, asking]);

  function ask(text: string) {
    const q = text.trim();
    if (q.length < 2 || pending) return;
    setAsking(q);
    setQuestion("");
    startTransition(async () => {
      const result = await askAssistantAction(q);
      const id = nextId.current++;
      setTurns((prev) => [
        ...prev,
        result.ok
          ? { id, question: q, status: "done", answer: result.answer }
          : { id, question: q, status: "error", message: result.message },
      ]);
      setAsking(null);
    });
  }

  return (
    <div className="grid gap-4">
      <section aria-label="Conversación" className="grid gap-4" aria-live="polite">
        {turns.length === 0 && !asking ? (
          <div className="rounded-xl border border-dashed p-5">
            <h2 className="font-medium">Prueba con una de estas preguntas</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              O escribe la tuya. Solo se cuentan las facturas que ya has confirmado.
            </p>
            <ul className="mt-4 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <li key={s}>
                  <Button variant="outline" size="sm" onClick={() => ask(s)} disabled={pending}>
                    {s}
                  </Button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {turns.map((turn) => (
          <article key={turn.id} className="grid gap-2" aria-label={turn.question}>
            <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2 text-sm text-primary-foreground">
              {turn.question}
            </p>
            {turn.status === "done" ? (
              <AnswerCard answer={turn.answer} onAsk={ask} disabled={pending} />
            ) : (
              <p
                role="alert"
                className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/5 p-3 text-sm"
              >
                <CircleAlert className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
                {turn.message}
              </p>
            )}
          </article>
        ))}

        {asking ? (
          <div className="grid gap-2">
            <p className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-4 py-2 text-sm text-primary-foreground">
              {asking}
            </p>
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden />
              Consultando tus facturas…
            </p>
          </div>
        ) : null}
        <div ref={endRef} />
      </section>

      <form
        className="sticky bottom-0 grid gap-2 rounded-xl border bg-background p-3 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
      >
        <Label htmlFor="pregunta" className="sr-only">
          Pregunta
        </Label>
        <div className="flex items-end gap-2">
          <Textarea
            id="pregunta"
            value={question}
            maxLength={QUESTION_MAX}
            rows={1}
            placeholder="Pregunta por tus gastos, pagos, proveedores o IVA…"
            className="max-h-40 min-h-10 resize-none"
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                ask(question);
              }
            }}
          />
          <Button
            type="submit"
            size="icon"
            disabled={pending || question.trim().length < 2}
            aria-label="Preguntar"
          >
            {pending ? <Loader2 className="animate-spin" /> : <ArrowUp />}
          </Button>
        </div>
      </form>
    </div>
  );
}

function AnswerCard({
  answer,
  onAsk,
  disabled,
}: {
  answer: AssistantAnswer;
  onAsk: (q: string) => void;
  disabled: boolean;
}) {
  const fallback = assistantFallbackNote(answer);
  const hidden = answer.total_references - answer.references.length;
  return (
    <div className="grid max-w-[95%] gap-3 rounded-2xl rounded-bl-sm border bg-card p-4 text-sm">
      <p className="text-base">{answer.text}</p>

      {answer.figures.length > 0 && answer.tool !== null ? (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
          {answer.figures.map((f) => (
            <div key={f.label} className="min-w-0">
              <dt className="truncate text-xs text-muted-foreground">{f.label}</dt>
              <dd className="font-medium tabular-nums">{f.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      {answer.references.length > 0 ? (
        <div>
          <h3 className="mb-1.5 text-xs font-medium text-muted-foreground">
            {answer.references.length === 1 ? "Factura" : "Facturas"} de las que sale la respuesta
          </h3>
          <ul className="divide-y rounded-lg border">
            {answer.references.map((r) => (
              <li key={r.id}>
                <Link
                  href={`/facturas/${r.id}/revisar`}
                  className="flex items-center gap-3 px-3 py-2 hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none"
                >
                  <FileText className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                  <span className="min-w-0 flex-1 truncate">
                    {r.supplier_name ?? "Sin proveedor"}
                    {r.invoice_number ? (
                      <span className="text-muted-foreground"> · {r.invoice_number}</span>
                    ) : null}
                  </span>
                  <span className="hidden text-xs text-muted-foreground sm:inline">
                    {r.due_date &&
                    answer.tool &&
                    ["due_soon", "pending_payments"].includes(answer.tool)
                      ? `vence ${formatDate(r.due_date)}`
                      : formatDate(r.issue_date)}
                  </span>
                  <span className="font-medium tabular-nums">
                    {formatMoney(r.total, r.currency)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          {hidden > 0 ? (
            <p className="mt-1.5 text-xs text-muted-foreground">
              Y {hidden} más.{" "}
              <Link href="/facturas" className="underline">
                Ver todas las facturas
              </Link>
            </p>
          ) : null}
        </div>
      ) : null}

      {answer.suggestions.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {answer.suggestions.map((s) => (
            <li key={s}>
              <Button variant="outline" size="sm" onClick={() => onAsk(s)} disabled={disabled}>
                {s}
              </Button>
            </li>
          ))}
        </ul>
      ) : null}

      {answer.notes.map((n) => (
        <p key={n} className="flex items-start gap-1.5 text-xs text-muted-foreground">
          <Info className="mt-px size-3.5 shrink-0" aria-hidden />
          {n}
        </p>
      ))}
      {fallback ? <p className="text-xs text-amber-700 dark:text-amber-400">{fallback}</p> : null}
      <p className="border-t pt-2 text-xs text-muted-foreground">
        {answer.period ? `Periodo: ${answer.period.label} · ` : ""}
        {engineLabel(answer)}
      </p>
    </div>
  );
}
