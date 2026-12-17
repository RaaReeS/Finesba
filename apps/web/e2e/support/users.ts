import { randomBytes } from "node:crypto";

import { expect, type Page } from "@playwright/test";

import { waitForEmailLink } from "./mailpit";

export function newCredentials() {
  return {
    name: "Ana Prueba",
    email: `e2e-${randomBytes(6).toString("hex")}@finesba.test`,
    password: `Clave-${randomBytes(6).toString("hex")}A1`,
  };
}

export type Credentials = ReturnType<typeof newCredentials>;

/** Registra un usuario por la interfaz y confirma su correo con el enlace real. */
export async function registerAndConfirm(page: Page, user: Credentials = newCredentials()) {
  await page.goto("/registro");
  await page.getByLabel("Nombre").fill(user.name);
  await page.getByLabel("Correo electrónico").fill(user.email);
  await page.getByLabel("Contraseña").fill(user.password);
  await page.getByLabel(/He leído la/).check();
  await page.getByRole("button", { name: "Crear cuenta" }).click();
  // El alta (hash de la contraseña + envío del correo) tarda más con varios tests en paralelo.
  await expect(page.getByText("Revisa tu correo")).toBeVisible({ timeout: 15_000 });

  const link = await waitForEmailLink(user.email, "Confirma tu correo");
  await page.goto(link);
  await expect(page).toHaveURL(/\/panel/);
  return user;
}

export async function signIn(page: Page, user: Credentials, path = "/iniciar-sesion") {
  await page.goto(path);
  await page.getByLabel("Correo electrónico").fill(user.email);
  await page.getByLabel("Contraseña", { exact: true }).fill(user.password);
  await page.getByRole("button", { name: "Iniciar sesión" }).click();
}

export async function signOut(page: Page) {
  await page.getByRole("button", { name: "Menú de usuario" }).click();
  await page.getByRole("menuitem", { name: "Cerrar sesión" }).click();
  await expect(page).toHaveURL(/\/iniciar-sesion/);
}
