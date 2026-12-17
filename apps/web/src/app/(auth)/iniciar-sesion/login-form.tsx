"use client";

import Link from "next/link";
import { useActionState } from "react";

import { signInAction } from "@/app/(auth)/actions";
import { FormField } from "@/components/forms/form-field";
import { FormMessage } from "@/components/forms/form-message";
import { SubmitButton } from "@/components/forms/submit-button";
import { initialFormState } from "@/lib/auth/schemas";

export function LoginForm({ next, notice }: { next?: string; notice?: string }) {
  const [state, action] = useActionState(signInAction, initialFormState);
  const shown =
    state.status === "idle" && notice ? { status: "error" as const, message: notice } : state;

  return (
    <form action={action} className="grid gap-4" noValidate>
      <FormMessage state={shown} />
      <input type="hidden" name="next" value={next ?? ""} />
      <FormField
        name="email"
        label="Correo electrónico"
        type="email"
        autoComplete="email"
        required
        defaultValue={state.values?.email}
        error={state.fieldErrors?.email}
      />
      <FormField
        name="password"
        label="Contraseña"
        type="password"
        autoComplete="current-password"
        required
        error={state.fieldErrors?.password}
        labelAction={
          <Link
            href="/recuperar-contrasena"
            className="text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
          >
            ¿La has olvidado?
          </Link>
        }
      />
      <SubmitButton className="w-full" pendingLabel="Iniciando sesión…">
        Iniciar sesión
      </SubmitButton>
    </form>
  );
}
