import type { CookieOptionsWithName } from "@supabase/ssr";

/**
 * Las cookies de sesión son httpOnly: el JavaScript del navegador no puede
 * leer los tokens, lo que limita el daño de un posible XSS. Es posible porque
 * la aplicación nunca usa el cliente de Supabase en el navegador: el inicio de
 * sesión y las llamadas al API se hacen desde el servidor de Next.js.
 */
export const authCookieOptions: CookieOptionsWithName = {
  httpOnly: true,
  sameSite: "lax",
  secure: process.env.NODE_ENV === "production",
  path: "/",
};
