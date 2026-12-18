import { expect, test } from "@playwright/test";

import { registerAndConfirm } from "./support/users";

test.describe("Landing", () => {
  test("las anclas de navegación llevan a cada sección", async ({ page }) => {
    await page.goto("/");
    const nav = page.getByRole("navigation", { name: "Principal" });
    await nav.getByRole("link", { name: "Preguntas" }).click();
    await expect(page.getByRole("heading", { name: "Lo que conviene saber" })).toBeInViewport();
  });

  test("las preguntas frecuentes se despliegan", async ({ page }) => {
    await page.goto("/#preguntas");
    const question = page.getByRole("button", { name: "¿Finesba emite facturas" });
    await question.click();
    await expect(page.getByText("No emite facturas, no presenta impuestos")).toBeVisible();
  });

  test("la ilustración del producto está identificada como datos ficticios", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("img", { name: /datos ficticios/ })).toBeVisible();
  });

  test("menú móvil", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto("/");
    await page.getByRole("button", { name: "Abrir menú" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("link", { name: "Crear cuenta" }).click();
    await expect(page).toHaveURL(/\/registro/);
  });

  test("enlace para saltar al contenido", async ({ page }) => {
    await page.goto("/");
    await page.keyboard.press("Tab");
    const skip = page.getByRole("link", { name: "Saltar al contenido" });
    await expect(skip).toBeFocused();
    await expect(skip).toBeVisible();
  });

  test("página 404 en español", async ({ page }) => {
    const response = await page.goto("/esta-pagina-no-existe");
    expect(response?.status()).toBe(404);
    await expect(page.getByRole("heading", { name: "Esta página no existe" })).toBeVisible();
  });
});

test.describe("Aplicación", () => {
  test("menú lateral plegable con Ctrl+B que recuerda su estado", async ({ page }) => {
    await registerAndConfirm(page);
    const sidebar = page.locator('[data-slot="sidebar"][data-state]');
    await expect(sidebar).toHaveAttribute("data-state", "expanded");

    // El atajo se registra al hidratar la página: esperamos a que termine de cargar.
    await page.waitForLoadState("networkidle");
    await page.keyboard.press("Control+b");
    await expect(sidebar).toHaveAttribute("data-state", "collapsed");

    await page.reload();
    await expect(sidebar).toHaveAttribute("data-state", "collapsed");
    await page.waitForLoadState("networkidle");

    await page.getByRole("button", { name: /Mostrar u ocultar el menú lateral/ }).click();
    await expect(sidebar).toHaveAttribute("data-state", "expanded");
  });

  test("la navegación marca la página actual", async ({ page }) => {
    await registerAndConfirm(page);
    const nav = page
      .getByRole("complementary", { name: "Navegación de la aplicación" })
      .or(page.locator('[data-slot="sidebar"]'));
    await expect(nav.getByRole("link", { name: "Panel", exact: true })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await nav.getByRole("link", { name: "Asistente", exact: true }).click();
    await expect(page).toHaveURL(/\/asistente$/);
    await expect(nav.getByRole("link", { name: "Asistente", exact: true })).toHaveAttribute(
      "aria-current",
      "page",
    );
    await nav.getByRole("link", { name: "Exportar", exact: true }).click();
    await expect(page).toHaveURL(/\/exportar$/);
    await expect(nav.getByRole("link", { name: "Exportar", exact: true })).toHaveAttribute(
      "aria-current",
      "page",
    );

    await nav.getByRole("link", { name: "Mi cuenta" }).click();
    await expect(page).toHaveURL(/\/cuenta/);
    await expect(page.getByRole("heading", { level: 1, name: "Mi cuenta" })).toBeVisible();
  });

  test("en móvil el menú lateral se abre como panel", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 800 });
    await registerAndConfirm(page);
    await page.getByRole("button", { name: /Mostrar u ocultar el menú lateral/ }).click();
    const panel = page.getByRole("dialog");
    await panel.getByRole("link", { name: "Mi cuenta" }).click();
    await expect(page).toHaveURL(/\/cuenta/);
    await expect(panel).toBeHidden();
  });
});
