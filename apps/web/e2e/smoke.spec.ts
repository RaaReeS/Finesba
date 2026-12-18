import { expect, test } from "@playwright/test";

test.describe("Humo", () => {
  test("la landing carga en español con el mensaje principal", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("lang", "es");
    await expect(
      page.getByRole("heading", {
        level: 1,
        name: "Convierte tus facturas en información útil, automáticamente.",
      }),
    ).toBeVisible();
  });

  test("la página de estado muestra el estado real de la API", async ({ page }) => {
    await page.goto("/estado");
    const status = page.getByRole("status");
    await expect(status).toContainText("API");
    await expect(status).toContainText("Operativo");
  });

  test("permite alternar el modo oscuro con teclado", async ({ page }) => {
    await page.goto("/");
    const toggle = page.getByRole("button", { name: "Cambiar entre modo claro y oscuro" });
    await toggle.focus();
    const wasDark = await page.locator("html").evaluate((el) => el.classList.contains("dark"));
    await page.keyboard.press("Enter");
    await expect(page.locator("html")).toHaveClass(wasDark ? /^(?!.*dark)/ : /dark/);
  });

  test("envía cabeceras de seguridad", async ({ request }) => {
    const response = await request.get("/");
    expect(response.headers()["x-content-type-options"]).toBe("nosniff");
    expect(response.headers()["x-powered-by"]).toBeUndefined();
  });
});
