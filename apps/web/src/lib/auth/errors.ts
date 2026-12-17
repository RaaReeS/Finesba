import type { AuthError } from "@supabase/supabase-js";

/**
 * Traduce los códigos de error de Supabase Auth a mensajes en español.
 * Los mensajes de credenciales son deliberadamente genéricos para no revelar
 * si un correo está registrado (enumeración de usuarios).
 */
const MESSAGES: Record<string, string> = {
  invalid_credentials: "Correo o contraseña incorrectos.",
  email_not_confirmed:
    "Debes confirmar tu correo antes de iniciar sesión. Revisa tu bandeja de entrada.",
  weak_password: "La contraseña es demasiado débil.",
  same_password: "La nueva contraseña debe ser distinta de la actual.",
  over_email_send_rate_limit:
    "Se han enviado demasiados correos. Espera unos minutos antes de volver a intentarlo.",
  over_request_rate_limit: "Demasiados intentos. Espera unos minutos.",
  otp_expired: "El enlace ha caducado o ya se ha utilizado. Solicita uno nuevo.",
  session_not_found: "Tu sesión ha caducado. Vuelve a iniciar sesión.",
  signup_disabled: "El registro de nuevas cuentas está desactivado.",
  reauthentication_needed: "Por seguridad, vuelve a iniciar sesión antes de continuar.",
};

export function authErrorMessage(error: AuthError | null | undefined): string {
  if (!error) return "Se ha producido un error inesperado.";
  return (error.code && MESSAGES[error.code]) || "No se ha podido completar la operación.";
}
