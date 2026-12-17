"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useActionState, useEffect, useState, useTransition } from "react";
import { toast } from "sonner";

import {
  changePasswordAction,
  deleteAccountAction,
  updateProfileAction,
  updateThemeAction,
} from "@/app/(app)/actions";
import { FormField } from "@/components/forms/form-field";
import { FormMessage } from "@/components/forms/form-message";
import { SubmitButton } from "@/components/forms/submit-button";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { type FormState, initialFormState, PASSWORD_RULES } from "@/lib/auth/schemas";
import { cn } from "@/lib/utils";

/** Notifica con un toast cuando una acción termina con éxito. */
function useSuccessToast(state: FormState) {
  useEffect(() => {
    if (state.status === "success" && state.message) toast.success(state.message);
  }, [state]);
}

export function ProfileForm({ fullName }: { fullName: string }) {
  const [state, action] = useActionState(updateProfileAction, initialFormState);
  useSuccessToast(state);
  return (
    <form action={action} className="grid max-w-md gap-4" noValidate>
      {state.status === "error" ? <FormMessage state={state} /> : null}
      <FormField
        name="fullName"
        label="Nombre"
        autoComplete="name"
        maxLength={120}
        defaultValue={fullName}
        error={state.fieldErrors?.fullName}
      />
      <div>
        <SubmitButton pendingLabel="Guardando…">Guardar cambios</SubmitButton>
      </div>
    </form>
  );
}

const THEMES = [
  { value: "system", label: "Sistema", icon: Monitor },
  { value: "light", label: "Claro", icon: Sun },
  { value: "dark", label: "Oscuro", icon: Moon },
] as const;

export function ThemePreference({ initial }: { initial: string }) {
  const { setTheme } = useTheme();
  const [selected, setSelected] = useState(initial);
  const [pending, startTransition] = useTransition();

  function choose(value: string) {
    setSelected(value);
    setTheme(value);
    startTransition(async () => {
      const result = await updateThemeAction(value);
      if (result.status === "error") toast.error(result.message);
    });
  }

  return (
    <div
      role="radiogroup"
      aria-label="Tema de la interfaz"
      className="flex flex-wrap gap-2"
      aria-busy={pending}
    >
      {THEMES.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          role="radio"
          aria-checked={selected === value}
          onClick={() => choose(value)}
          className={cn(
            "inline-flex items-center gap-2 rounded-md border px-3 py-2 text-sm transition-colors",
            "focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
            selected === value
              ? "border-primary bg-accent text-accent-foreground"
              : "hover:bg-muted",
          )}
        >
          <Icon className="size-4" aria-hidden="true" />
          {label}
        </button>
      ))}
    </div>
  );
}

export function ChangePasswordForm() {
  const [state, action] = useActionState(changePasswordAction, initialFormState);
  useSuccessToast(state);

  // React 19 vacía automáticamente los campos del formulario tras la acción.
  return (
    <form action={action} className="grid max-w-md gap-4" noValidate>
      {state.status === "error" && state.message ? <FormMessage state={state} /> : null}
      <FormField
        name="currentPassword"
        label="Contraseña actual"
        type="password"
        autoComplete="current-password"
        required
        error={state.fieldErrors?.currentPassword}
      />
      <FormField
        name="password"
        label="Nueva contraseña"
        type="password"
        autoComplete="new-password"
        required
        hint={PASSWORD_RULES}
        error={state.fieldErrors?.password}
      />
      <FormField
        name="confirmPassword"
        label="Repite la nueva contraseña"
        type="password"
        autoComplete="new-password"
        required
        error={state.fieldErrors?.confirmPassword}
      />
      <div>
        <SubmitButton pendingLabel="Actualizando…">Cambiar contraseña</SubmitButton>
      </div>
    </form>
  );
}

export function DeleteAccountDialog() {
  const [state, action] = useActionState(deleteAccountAction, initialFormState);
  const [confirmation, setConfirmation] = useState("");

  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button variant="destructive">Eliminar cuenta</Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <form action={action} className="grid gap-4">
          <AlertDialogHeader>
            <AlertDialogTitle>¿Eliminar tu cuenta definitivamente?</AlertDialogTitle>
            <AlertDialogDescription>
              Se borrarán tu perfil y todas las facturas, documentos y proveedores de tu espacio de
              trabajo personal. Esta acción no se puede deshacer.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {state.status === "error" && state.message ? <FormMessage state={state} /> : null}
          <FormField
            name="confirmation"
            label="Escribe ELIMINAR para confirmar"
            autoComplete="off"
            value={confirmation}
            onChange={(e) => setConfirmation(e.target.value)}
            error={state.fieldErrors?.confirmation}
          />
          <AlertDialogFooter>
            <AlertDialogCancel type="button">Cancelar</AlertDialogCancel>
            <SubmitButton
              variant="destructive"
              disabled={confirmation !== "ELIMINAR"}
              pendingLabel="Eliminando…"
            >
              Eliminar cuenta
            </SubmitButton>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}
