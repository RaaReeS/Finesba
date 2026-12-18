"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";

import { AI_PROVIDER_IDS } from "@/lib/ai";
import { QUESTION_MAX, type AssistantAnswer } from "@/lib/assistant";
import { updateAiSettings } from "@/lib/api/ai";
import { askAssistant } from "@/lib/api/assistant";
import { ApiError } from "@/lib/api/client";
import { deleteAccount, updateProfile, updateSettings } from "@/lib/api/me";
import { authErrorMessage } from "@/lib/auth/errors";
import { changePasswordSchema, fieldErrorsFrom, type FormState } from "@/lib/auth/schemas";
import { createSupabaseServerClient } from "@/lib/supabase/server";

export async function signOutAction() {
  const supabase = await createSupabaseServerClient();
  await supabase.auth.signOut();
  redirect("/iniciar-sesion");
}

function apiErrorState(error: unknown): FormState {
  if (error instanceof ApiError) return { status: "error", message: error.message };
  throw error;
}

const profileSchema = z.object({
  fullName: z.string().trim().max(120, { error: "El nombre es demasiado largo." }),
});

export async function updateProfileAction(_: FormState, formData: FormData): Promise<FormState> {
  const parsed = profileSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { status: "error", fieldErrors: fieldErrorsFrom(parsed.error) };
  try {
    await updateProfile({ full_name: parsed.data.fullName || null });
  } catch (error) {
    return apiErrorState(error);
  }
  revalidatePath("/", "layout");
  return { status: "success", message: "Perfil actualizado." };
}

const themeSchema = z.enum(["system", "light", "dark"]);

export async function updateThemeAction(theme: string): Promise<FormState> {
  const parsed = themeSchema.safeParse(theme);
  if (!parsed.success) return { status: "error", message: "Tema no válido." };
  try {
    await updateSettings({ theme: parsed.data });
  } catch (error) {
    return apiErrorState(error);
  }
  return { status: "success", message: "Preferencia guardada." };
}

export async function updateAiProviderAction(
  provider: string,
  consent: boolean,
): Promise<FormState> {
  const parsed = z.enum(AI_PROVIDER_IDS).safeParse(provider);
  if (!parsed.success) return { status: "error", message: "Proveedor no válido." };
  try {
    await updateAiSettings(parsed.data, consent === true);
  } catch (error) {
    return apiErrorState(error);
  }
  revalidatePath("/cuenta");
  return { status: "success", message: "Preferencia guardada." };
}

export async function changePasswordAction(_: FormState, formData: FormData): Promise<FormState> {
  const parsed = changePasswordSchema.safeParse(Object.fromEntries(formData));
  if (!parsed.success) return { status: "error", fieldErrors: fieldErrorsFrom(parsed.error) };

  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getClaims();
  const email = data?.claims.email;
  if (typeof email !== "string") return { status: "error", message: "Tu sesión ha caducado." };

  // Reautenticación: cambiar la contraseña exige conocer la actual. Así, una
  // sesión robada o un equipo desbloqueado no bastan para apropiarse de la cuenta.
  const reauth = await supabase.auth.signInWithPassword({
    email,
    password: parsed.data.currentPassword,
  });
  if (reauth.error) {
    return {
      status: "error",
      fieldErrors: { currentPassword: "La contraseña actual no es correcta." },
    };
  }

  const { error } = await supabase.auth.updateUser({ password: parsed.data.password });
  if (error) return { status: "error", message: authErrorMessage(error) };
  return { status: "success", message: "Contraseña actualizada." };
}

export async function deleteAccountAction(_: FormState, formData: FormData): Promise<FormState> {
  if (formData.get("confirmation") !== "ELIMINAR") {
    return {
      status: "error",
      fieldErrors: { confirmation: "Escribe ELIMINAR en mayúsculas para confirmar." },
    };
  }
  try {
    await deleteAccount();
  } catch (error) {
    return apiErrorState(error);
  }
  // El usuario ya no existe: se limpian las cookies de sesión locales.
  const supabase = await createSupabaseServerClient();
  await supabase.auth.signOut({ scope: "local" });
  redirect("/cuenta-eliminada");
}

export type AskResult = { ok: true; answer: AssistantAnswer } | { ok: false; message: string };

const questionSchema = z
  .string()
  .trim()
  .min(2, { error: "Escribe una pregunta." })
  .max(QUESTION_MAX, { error: `Máximo ${QUESTION_MAX} caracteres.` });

export async function askAssistantAction(question: string): Promise<AskResult> {
  const parsed = questionSchema.safeParse(question);
  if (!parsed.success)
    return { ok: false, message: parsed.error.issues[0]?.message ?? "Pregunta no válida." };
  try {
    return { ok: true, answer: await askAssistant(parsed.data) };
  } catch (error) {
    if (error instanceof ApiError) return { ok: false, message: error.message };
    throw error;
  }
}
