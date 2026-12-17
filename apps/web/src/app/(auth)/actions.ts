"use server";

import { redirect } from "next/navigation";

import { serverEnv } from "@/lib/env";
import { authErrorMessage } from "@/lib/auth/errors";
import { safeNextPath } from "@/lib/auth/redirect";
import {
  emailSchema,
  fieldErrorsFrom,
  type FormState,
  resetPasswordSchema,
  signInSchema,
  signUpSchema,
} from "@/lib/auth/schemas";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/*
 * Server Actions de autenticación. Se ejecutan en el servidor: validan con zod
 * (la validación del navegador es solo una ayuda) y hablan con Supabase Auth.
 */

export async function signInAction(_: FormState, formData: FormData): Promise<FormState> {
  const parsed = signInSchema.safeParse(Object.fromEntries(formData));
  const values = { email: String(formData.get("email") ?? "") };
  if (!parsed.success) {
    return { status: "error", fieldErrors: fieldErrorsFrom(parsed.error), values };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.signInWithPassword(parsed.data);
  if (error) return { status: "error", message: authErrorMessage(error), values };

  redirect(safeNextPath(formData.get("next")));
}

export async function signUpAction(_: FormState, formData: FormData): Promise<FormState> {
  const parsed = signUpSchema.safeParse(Object.fromEntries(formData));
  const values = {
    fullName: String(formData.get("fullName") ?? ""),
    email: String(formData.get("email") ?? ""),
  };
  if (!parsed.success) {
    return { status: "error", fieldErrors: fieldErrorsFrom(parsed.error), values };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.signUp({
    email: parsed.data.email,
    password: parsed.data.password,
    options: {
      data: { full_name: parsed.data.fullName },
      emailRedirectTo: `${serverEnv().SITE_URL}/panel`,
    },
  });
  if (error) return { status: "error", message: authErrorMessage(error), values };

  // Mismo mensaje aunque el correo ya estuviera registrado (Supabase no lo revela):
  // así nadie puede averiguar qué direcciones tienen cuenta.
  return {
    status: "success",
    message: "Te hemos enviado un enlace de confirmación. Revisa tu bandeja de entrada.",
    values: { email: parsed.data.email },
  };
}

export async function resendConfirmationAction(
  _: FormState,
  formData: FormData,
): Promise<FormState> {
  const parsed = emailSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { status: "error", message: "Correo no válido." };

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.resend({ type: "signup", email: parsed.data.email });
  if (error) return { status: "error", message: authErrorMessage(error) };
  return { status: "success", message: "Correo reenviado.", values: parsed.data };
}

export async function requestPasswordResetAction(
  _: FormState,
  formData: FormData,
): Promise<FormState> {
  const parsed = emailSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) {
    return {
      status: "error",
      fieldErrors: fieldErrorsFrom(parsed.error),
      values: { email: String(formData.get("email") ?? "") },
    };
  }

  const supabase = await createSupabaseServerClient();
  const { error } = await supabase.auth.resetPasswordForEmail(parsed.data.email, {
    redirectTo: `${serverEnv().SITE_URL}/restablecer-contrasena`,
  });
  // Solo se informa de límites de envío; el resto de errores no se revelan.
  if (error?.code === "over_email_send_rate_limit") {
    return { status: "error", message: authErrorMessage(error), values: parsed.data };
  }
  return {
    status: "success",
    message:
      "Si existe una cuenta con ese correo, recibirás un enlace para restablecer la contraseña.",
  };
}

export async function resetPasswordAction(_: FormState, formData: FormData): Promise<FormState> {
  const parsed = resetPasswordSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { status: "error", fieldErrors: fieldErrorsFrom(parsed.error) };

  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getClaims();
  if (!data?.claims) {
    return {
      status: "error",
      message: "El enlace ha caducado. Solicita de nuevo el restablecimiento.",
    };
  }
  const { error } = await supabase.auth.updateUser({ password: parsed.data.password });
  if (error) return { status: "error", message: authErrorMessage(error) };

  redirect("/panel?aviso=contrasena-actualizada");
}
