import { expect, test } from "@playwright/test";

import { waitForEmailLink } from "./support/mailpit";
import { newCredentials, registerAndConfirm, signIn, signOut } from "./support/users";

test.describe("Autenticación", () => {
  test("las rutas privadas redirigen al inicio de sesión conservando el destino", async ({
    page,
  }) => {
    await page.goto("/cuenta");
    await expect(page).toHaveURL(/\/iniciar-sesion\?next=%2Fcuenta/);
  });

  test("registro, verificación de correo, cierre e inicio de sesión", async ({ page }) => {
    const user = await registerAndConfirm(page);
    await expect(page.getByRole("heading", { name: "Hola, Ana" })).toBeVisible();
    await expect(page.getByText("Correo confirmado")).toBeVisible();

    await signOut(page);
    await page.goto("/panel");
    await expect(page).toHaveURL(/\/iniciar-sesion/);

    await signIn(page, { ...user, password: "ContraseñaIncorrecta1" });
    await expect(
      page.getByRole("alert").filter({ hasText: "Correo o contraseña incorrectos" }),
    ).toBeVisible();

    await signIn(page, user);
    await expect(page).toHaveURL(/\/panel/);
  });

  test("no se puede iniciar sesión sin confirmar el correo", async ({ page }) => {
    const user = newCredentials();
    await page.goto("/registro");
    await page.getByLabel("Nombre").fill(user.name);
    await page.getByLabel("Correo electrónico").fill(user.email);
    await page.getByLabel("Contraseña").fill(user.password);
    await page.getByLabel(/He leído la/).check();
    await page.getByRole("button", { name: "Crear cuenta" }).click();
    await expect(page.getByText("Revisa tu correo")).toBeVisible();

    await signIn(page, user);
    await expect(
      page.getByRole("alert").filter({ hasText: "Debes confirmar tu correo" }),
    ).toBeVisible();
  });

  test("valida la contraseña en el servidor y muestra errores accesibles", async ({ page }) => {
    await page.goto("/registro");
    await page.getByLabel("Nombre").fill("Ana");
    await page.getByLabel("Correo electrónico").fill("ana@finesba.test");
    await page.getByLabel("Contraseña").fill("corta");
    await page.getByRole("button", { name: "Crear cuenta" }).click();
    const password = page.getByLabel("Contraseña");
    await expect(password).toHaveAttribute("aria-invalid", "true");
    await expect(page.getByText("al menos 10 caracteres")).toBeVisible();
    await expect(page.getByText("Debes aceptar la política de privacidad")).toBeVisible();
  });

  test("ignora redirecciones a sitios externos tras iniciar sesión", async ({ page }) => {
    const user = await registerAndConfirm(page);
    await signOut(page);
    await signIn(page, user, "/iniciar-sesion?next=//evil.example");
    await expect(page).toHaveURL(/localhost:\d+\/panel/);
  });

  test("recuperación de contraseña con enlace por correo", async ({ page }) => {
    const user = await registerAndConfirm(page);
    await signOut(page);

    await page.goto("/recuperar-contrasena");
    await page.getByLabel("Correo electrónico").fill(user.email);
    await page.getByRole("button", { name: "Enviar enlace" }).click();
    await expect(page.getByRole("status")).toContainText("Si existe una cuenta");

    const link = await waitForEmailLink(user.email, "Restablece tu contraseña");
    await page.goto(link);
    await expect(page).toHaveURL(/\/restablecer-contrasena/);
    const newPassword = "NuevaClave-2026x";
    await page.getByLabel("Nueva contraseña", { exact: true }).fill(newPassword);
    await page.getByLabel("Repite la contraseña").fill(newPassword);
    await page.getByRole("button", { name: "Guardar contraseña" }).click();
    await expect(page).toHaveURL(/\/panel/);

    await signOut(page);
    await signIn(page, { ...user, password: newPassword });
    await expect(page).toHaveURL(/\/panel/);
  });

  test("un enlace de correo manipulado no inicia sesión", async ({ page }) => {
    await page.goto("/auth/confirm?token_hash=falso&type=email&next=/panel");
    await expect(page).toHaveURL(/\/iniciar-sesion\?error=enlace-invalido/);
    await expect(page.getByRole("alert").filter({ hasText: "no es válido" })).toBeVisible();
  });

  test("las cookies de sesión no son accesibles desde JavaScript", async ({ page, context }) => {
    await registerAndConfirm(page);
    const authCookies = (await context.cookies()).filter((c) => c.name.includes("auth-token"));
    expect(authCookies.length).toBeGreaterThan(0);
    for (const cookie of authCookies) expect(cookie.httpOnly).toBe(true);
    expect(await page.evaluate(() => document.cookie)).not.toContain("auth-token");
  });
});

test.describe("Mi cuenta", () => {
  test("editar perfil, cambiar contraseña y eliminar la cuenta", async ({ page }) => {
    const user = await registerAndConfirm(page);
    await page.goto("/cuenta");

    await page.getByLabel("Nombre").fill("Ana María Prueba");
    await page.getByRole("button", { name: "Guardar cambios" }).click();
    await expect(page.getByText("Perfil actualizado")).toBeVisible();
    await page.goto("/panel");
    await expect(page.getByRole("heading", { name: "Hola, Ana" })).toBeVisible();

    await page.goto("/cuenta");
    await page.getByLabel("Contraseña actual", { exact: true }).fill("Incorrecta-123");
    await page.getByLabel("Nueva contraseña", { exact: true }).fill("OtraClave-2026x");
    await page.getByLabel("Repite la nueva contraseña").fill("OtraClave-2026x");
    await page.getByRole("button", { name: "Cambiar contraseña" }).click();
    await expect(page.getByText("La contraseña actual no es correcta")).toBeVisible();

    await page.getByLabel("Contraseña actual", { exact: true }).fill(user.password);
    await page.getByLabel("Nueva contraseña", { exact: true }).fill("OtraClave-2026x");
    await page.getByLabel("Repite la nueva contraseña").fill("OtraClave-2026x");
    await page.getByRole("button", { name: "Cambiar contraseña" }).click();
    await expect(page.getByText("Contraseña actualizada")).toBeVisible();

    await page.getByRole("button", { name: "Eliminar cuenta" }).click();
    const dialog = page.getByRole("alertdialog");
    const confirm = dialog.getByRole("button", { name: "Eliminar cuenta" });
    await expect(confirm).toBeDisabled();
    await dialog.getByLabel("Escribe ELIMINAR para confirmar").fill("ELIMINAR");
    await confirm.click();
    await expect(page).toHaveURL(/\/cuenta-eliminada/);

    await signIn(page, { ...user, password: "OtraClave-2026x" });
    await expect(
      page.getByRole("alert").filter({ hasText: "Correo o contraseña incorrectos" }),
    ).toBeVisible();
  });
});
