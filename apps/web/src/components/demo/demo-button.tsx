"use client";

import { FlaskConical } from "lucide-react";
import type { ComponentProps } from "react";
import { useActionState } from "react";

import { SubmitButton } from "@/components/forms/submit-button";
import { type DemoState, startDemoAction } from "@/lib/demo/actions";

const initial: DemoState = { status: "idle" };

/** Crea una cuenta temporal con datos ficticios y entra en ella. */
export function DemoButton({
  label = "Probar la demo",
  ...props
}: { label?: string } & Omit<ComponentProps<typeof SubmitButton>, "children">) {
  const [state, action] = useActionState(startDemoAction, initial);
  return (
    <form action={action} className="grid gap-2">
      <SubmitButton pendingLabel="Preparando la demo…" {...props}>
        <FlaskConical aria-hidden="true" />
        {label}
      </SubmitButton>
      {state.status === "error" ? (
        <p role="alert" className="max-w-xs text-sm text-destructive">
          {state.message}
        </p>
      ) : null}
    </form>
  );
}
