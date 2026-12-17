"use client";

import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useActionState } from "react";

import { resendConfirmationAction, signUpAction } from "@/app/(auth)/actions";
import { FormField } from "@/components/forms/form-field";
import { FormMessage } from "@/components/forms/form-message";
import { SubmitButton } from "@/components/forms/submit-button";
import { initialFormState, PASSWORD_RULES } from "@/lib/auth/schemas";

export function SignUpForm() {
  const [state, action] = useActionState(signUpAction, initialFormState);

  if (state.status === "success") return <CheckYourEmail email={state.values?.email ?? ""} />;

  return (
    <form action={action} className="grid gap-4" noValidate>
      <FormMessage state={state} />
      <FormField
        name="fullName"
        label="Nombre"
        autoComplete="name"
        required
        maxLength={120}
        defaultValue={state.values?.fullName}
        error={state.fieldErrors?.fullName}
      />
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
        autoComplete="new-password"
        required
        minLength={10}
        hint={PASSWORD_RULES}
        error={state.fieldErrors?.password}
      />
      <div className="grid gap-1">
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            name="acceptPrivacy"
            required
            className="mt-0.5 size-4 accent-primary"
            aria-invalid={state.fieldErrors?.acceptPrivacy ? true : undefined}
            aria-describedby={state.fieldErrors?.acceptPrivacy ? "acceptPrivacy-error" : undefined}
          />
          <span className="text-muted-foreground">
            He leído la{" "}
            <Link
              href="/privacidad"
              className="text-foreground underline underline-offset-4"
              target="_blank"
            >
              política de privacidad
            </Link>
            .
          </span>
        </label>
        {state.fieldErrors?.acceptPrivacy ? (
          <p id="acceptPrivacy-error" className="text-xs font-medium text-destructive">
            {state.fieldErrors.acceptPrivacy}
          </p>
        ) : null}
      </div>
      <SubmitButton className="w-full" pendingLabel="Creando cuenta…">
        Crear cuenta
      </SubmitButton>
    </form>
  );
}

function CheckYourEmail({ email }: { email: string }) {
  const [state, action] = useActionState(resendConfirmationAction, initialFormState);
  return (
    <div className="grid gap-4 text-sm" role="status">
      <div className="flex items-start gap-3">
        <MailCheck className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden="true" />
        <div className="grid gap-1">
          <p className="font-medium">Revisa tu correo</p>
          <p className="text-muted-foreground">
            Hemos enviado un enlace de confirmación a{" "}
            <strong className="text-foreground">{email}</strong>. Ábrelo para activar tu cuenta.
          </p>
        </div>
      </div>
      <FormMessage state={state} />
      <form action={action}>
        <input type="hidden" name="email" value={email} />
        <SubmitButton variant="outline" className="w-full" pendingLabel="Reenviando…">
          Reenviar correo
        </SubmitButton>
      </form>
    </div>
  );
}
