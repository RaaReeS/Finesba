import { z } from "zod";

/** Mismos requisitos que la configuración de Supabase Auth (supabase/config.jsonc). */
export const PASSWORD_RULES = "Mínimo 10 caracteres, con mayúsculas, minúsculas y números.";

const email = z.email({ error: "Introduce un correo electrónico válido." }).max(254).trim();

const newPassword = z
  .string()
  .min(10, { error: "La contraseña debe tener al menos 10 caracteres." })
  .max(72, { error: "La contraseña no puede superar los 72 caracteres." })
  .regex(/[a-z]/, { error: "Incluye al menos una letra minúscula." })
  .regex(/[A-Z]/, { error: "Incluye al menos una letra mayúscula." })
  .regex(/[0-9]/, { error: "Incluye al menos un número." });

export const signInSchema = z.object({
  email,
  password: z.string().min(1, { error: "Introduce tu contraseña." }).max(72),
});

export const signUpSchema = z.object({
  fullName: z
    .string()
    .trim()
    .min(1, { error: "Introduce tu nombre." })
    .max(120, { error: "El nombre es demasiado largo." }),
  email,
  password: newPassword,
  acceptPrivacy: z.literal("on", { error: "Debes aceptar la política de privacidad." }),
});

export const emailSchema = z.object({ email });

export const resetPasswordSchema = z
  .object({ password: newPassword, confirmPassword: z.string() })
  .refine((d) => d.password === d.confirmPassword, {
    error: "Las contraseñas no coinciden.",
    path: ["confirmPassword"],
  });

export const changePasswordSchema = z
  .object({
    currentPassword: z.string().min(1, { error: "Introduce tu contraseña actual." }).max(72),
    password: newPassword,
    confirmPassword: z.string(),
  })
  .refine((d) => d.password === d.confirmPassword, {
    error: "Las contraseñas no coinciden.",
    path: ["confirmPassword"],
  });

export type FieldErrors = Partial<Record<string, string>>;

export type FormState = {
  status: "idle" | "error" | "success";
  message?: string;
  fieldErrors?: FieldErrors;
  /** Valores a conservar en el formulario tras un error (nunca contraseñas). */
  values?: Record<string, string>;
};

export const initialFormState: FormState = { status: "idle" };

export function fieldErrorsFrom(error: z.ZodError): FieldErrors {
  const out: FieldErrors = {};
  for (const issue of error.issues) {
    const key = String(issue.path[0] ?? "form");
    out[key] ??= issue.message;
  }
  return out;
}
