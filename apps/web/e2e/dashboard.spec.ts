import { expect, type Page, test } from "@playwright/test";

import { confirmedInvoice, waitForHydration } from "./support/invoices";
import { registerAndConfirm } from "./support/users";

// Requiere el API y el worker en marcha. La factura de ejemplo es de noviembre de
// 2026 (145,20 € con 25,20 € de IVA): el periodo se fija para no depender de la fecha.
const NOVEMBER = "/panel?periodo=personalizado&desde=2026-11-01&hasta=2026-11-30";

function kpi(page: Page, label: string) {
  return page
    .getByRole("region", { name: "Indicadores" })
    .getByRole("listitem")
    .filter({ hasText: label });
}

test.describe("Dashboard (requiere el worker)", () => {
  test("sin facturas muestra cómo empezar", async ({ page }) => {
    await registerAndConfirm(page);
    await page.goto("/panel");
    await expect(page.getByText("Todavía no has subido facturas")).toBeVisible();
    await expect(
      page.locator("#contenido").getByRole("link", { name: "Subir facturas" }),
    ).toBeVisible();
  });

  test("indicadores, gráficas, filtros y vencimientos con datos reales", async ({ page }) => {
    test.setTimeout(90_000);
    await confirmedInvoice(page);
    await page.goto(NOVEMBER);

    await expect(page.getByText("Del 01/11/2026 al 30/11/2026.")).toBeVisible();
    await expect(kpi(page, "Gasto en el periodo")).toContainText("145,20 €");
    await expect(kpi(page, "Gasto en el periodo")).toContainText("1 factura confirmada");
    await expect(kpi(page, "IVA soportado")).toContainText("25,20 €");
    await expect(kpi(page, "Facturas procesadas")).toContainText("1");
    await expect(kpi(page, "Pendientes de pago")).toContainText("145,20 €");
    await expect(kpi(page, "Proveedores")).toContainText("1 en total");
    await expect(kpi(page, "Ahorro de tiempo estimado")).toContainText(
      /\d+ datos leídos automáticamente y confirmados sin cambios × 8 s por dato/,
    );

    // Rankings con el importe escrito (sirven de tabla).
    await expect(
      page.getByRole("list", { name: "Gasto por categoría", exact: true }),
    ).toContainText("Sin categoría");
    await expect(
      page.getByRole("list", { name: "Gasto por proveedor", exact: true }),
    ).toContainText("Papelería Ejemplo S.L.");
    // Tabla de la evolución mensual.
    await page.getByText("Ver los datos en una tabla").click();
    const row = page.getByRole("row", { name: /noviembre de 2026/i });
    await expect(row).toContainText("145,20 €");
    // La gráfica se dibuja (una barra por mes del periodo).
    await expect(page.locator(".recharts-bar-rectangle").first()).toBeVisible();

    // Filtro de estado: sin facturas pendientes de revisión en noviembre.
    await waitForHydration(page, 'button[aria-label="Estado"]');
    await page.getByRole("combobox", { name: "Estado" }).click();
    await page.getByRole("option", { name: "Pendientes de revisión" }).click();
    await expect(page).toHaveURL(/estado=needs_review/);
    await expect(page.getByText("No hay facturas con estos filtros")).toBeVisible();
    await page.getByRole("link", { name: "Quitar filtros" }).first().click();
    await expect(page).toHaveURL(/\/panel$/);

    // Periodo imposible escrito a mano: aviso, sin romper la página.
    await page.goto("/panel?periodo=personalizado&desde=2026-12-01&hasta=2026-01-01");
    await expect(
      page.getByRole("alert").filter({ hasText: "El periodo no es válido" }),
    ).toBeVisible();

    // Al marcarla como pagada, cambia el indicador.
    await page.goto(NOVEMBER);
    await page.getByRole("link", { name: /Pendientes de pago/ }).click();
    await expect(page).toHaveURL(/\/facturas\?pago=pending/);
    await page.getByRole("link", { name: "Papelería Ejemplo S.L." }).first().click();
    const details = page.getByRole("form", { name: "Organización y pago" });
    await waitForHydration(page, "textarea");
    await details.getByLabel("Pagada").check();
    await details.getByLabel("Fecha de pago").fill("2026-11-20");
    await details.getByRole("button", { name: "Guardar detalles" }).click();
    await expect(page.getByText("Detalles guardados.")).toBeVisible();
    await page.goto(NOVEMBER);
    await expect(kpi(page, "Pagadas")).toContainText("145,20 €");
    await expect(kpi(page, "Pendientes de pago")).toContainText("0,00 €");
  });
});
