import "server-only";

import { cache } from "react";
import { z } from "zod";

import { apiFetch } from "@/lib/api/client";

const themeSchema = z.enum(["system", "light", "dark"]);

export const meSchema = z.object({
  id: z.uuid(),
  email: z.string().nullable(),
  profile: z.object({
    full_name: z.string().nullable(),
    default_organization_id: z.uuid().nullable(),
  }),
  settings: z.object({
    theme: themeSchema,
    locale: z.string(),
    currency: z.string(),
    email_notifications: z.boolean(),
    ai_provider: z.string(),
  }),
  organizations: z.array(
    z.object({
      id: z.uuid(),
      name: z.string(),
      role: z.enum(["owner", "admin", "member", "viewer"]),
      is_personal: z.boolean(),
      is_demo: z.boolean(),
      demo_expires_at: z.string().nullable(),
    }),
  ),
});

export type Me = z.infer<typeof meSchema>;
export type Theme = z.infer<typeof themeSchema>;

/** Memorizado por petición: layout y páginas comparten una sola llamada al API. */
export const getMe = cache(async (): Promise<Me> => {
  const res = await apiFetch("/v1/me");
  return meSchema.parse(await res.json());
});

export async function updateProfile(data: { full_name: string | null }): Promise<Me> {
  const res = await apiFetch("/v1/me/profile", { method: "PATCH", body: JSON.stringify(data) });
  return meSchema.parse(await res.json());
}

export async function updateSettings(data: {
  theme?: Theme;
  email_notifications?: boolean;
}): Promise<Me> {
  const res = await apiFetch("/v1/me/settings", { method: "PATCH", body: JSON.stringify(data) });
  return meSchema.parse(await res.json());
}

export async function deleteAccount(): Promise<void> {
  await apiFetch("/v1/me", {
    method: "DELETE",
    body: JSON.stringify({ confirmation: "ELIMINAR" }),
  });
}

/** ¿El rol en el espacio de trabajo activo permite modificar datos? (viewer = solo lectura) */
export async function canWriteActiveOrg(): Promise<boolean> {
  const me = await getMe();
  const org = me.organizations.find((o) => o.id === me.profile.default_organization_id);
  return org !== undefined && org.role !== "viewer";
}
