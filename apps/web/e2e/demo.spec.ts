import { expect, test } from "@playwright/test";

import { waitForHydration } from "./support/invoices";

test.describe("modo demostración", () => {
  test("entra sin datos personales y ve datos ficticios marcados como tales", async ({ page }) => {
    test.setTimeout(120_000);
    await page.goto("/");
    await waitForHydration(page, "main form button");
    await page.getByRole("button", { name: "Probar la demo" }).first().click();
    await expect(page).toHaveURL(/\/panel/, { timeout: 60_000 });

    const banner = page.getByRole("note", { name: "Modo demostración" });
    await expect(banner).toContainText("Todos los datos son ficticios");
    await expect(banner).toContainText("No subas documentos reales");

    // Las 8 facturas con errores pasan por el procesamiento real del worker.
    await expect(async () => {
      await page.reload();
      await expect(page.getByText("Tienes 8 facturas pendientes de revisión")).toBeVisible({
        timeout: 2_000,
      });
    }).toPass({ timeout: 60_000 });

    await page.goto("/proveedores");
    await expect(page.getByText("Alquileres Demo Centro S.L.")).toBeVisible();

    await page.goto("/cuenta");
    await expect(
      page.getByText("En la demostración las facturas se leen solo con reglas"),
    ).toBeVisible();
  });
});
