import { readFile } from "node:fs/promises";

import { expect, type Page, test } from "@playwright/test";

import { confirmedInvoice, waitForHydration } from "./support/invoices";

async function download(page: Page, trigger: () => Promise<void>) {
  const [file] = await Promise.all([page.waitForEvent("download"), trigger()]);
  const path = await file.path();
  return { name: file.suggestedFilename(), data: await readFile(path) };
}

test.describe("exportación", () => {
  test("descarga CSV, Excel e informe PDF con filtros, y avisa de un periodo inválido", async ({
    page,
  }) => {
    test.setTimeout(90_000);
    await confirmedInvoice(page);
    await page.goto("/exportar");
    await expect(page.getByRole("heading", { level: 1, name: "Exportar" })).toBeVisible();
    // Por defecto: Excel y solo confirmadas.
    await expect(page.getByRole("radio", { name: /^Excel/ })).toBeChecked();
    await expect(page.getByRole("radio", { name: /^Solo confirmadas/ })).toBeChecked();

    await page.getByRole("radio", { name: /^CSV/ }).check();
    const csv = await download(page, () => page.getByRole("button", { name: "Descargar" }).click());
    expect(csv.name).toMatch(/^finesba-facturas-\d{4}-\d{2}-\d{2}\.csv$/);
    const text = csv.data.toString("utf-8");
    expect(text.charCodeAt(0)).toBe(0xfeff); // BOM para Excel
    const [header, row, ...rest] = text.slice(1).trim().split("\r\n");
    expect(header).toContain("Número;Fecha de emisión;Vencimiento;Proveedor");
    expect(row).toContain("Papelería Ejemplo S.L.");
    expect(row).toContain("145,20");
    expect(rest).toHaveLength(0);

    // Una categoría sin facturas: el archivo solo trae la cabecera.
    await page.getByRole("checkbox", { name: "Tecnología" }).check();
    const empty = await download(page, () =>
      page.getByRole("button", { name: "Descargar" }).click(),
    );
    expect(empty.data.toString("utf-8").trim().split("\r\n")).toHaveLength(1);
    await page.getByRole("checkbox", { name: "Tecnología" }).uncheck();
    await page.getByRole("checkbox", { name: "Sin categoría" }).check();

    await page.getByRole("radio", { name: /^Excel/ }).check();
    const xlsx = await download(page, () =>
      page.getByRole("button", { name: "Descargar" }).click(),
    );
    expect(xlsx.name).toMatch(/\.xlsx$/);
    expect(xlsx.data.subarray(0, 2).toString()).toBe("PK"); // un .xlsx es un ZIP

    await page.getByRole("radio", { name: /^Informe PDF/ }).check();
    const pdf = await download(page, () => page.getByRole("button", { name: "Descargar" }).click());
    expect(pdf.name).toMatch(/^finesba-informe-.*\.pdf$/);
    expect(pdf.data.subarray(0, 4).toString()).toBe("%PDF");

    // Periodo al revés: vuelve al formulario con el aviso y lo elegido.
    await page.getByLabel("Desde").fill("2026-12-31");
    await page.getByLabel("Hasta").fill("2026-01-01");
    await page.getByRole("button", { name: "Descargar" }).click();
    await expect(page).toHaveURL(/\/exportar\?.*error=invalida/);
    await expect(page.locator("#contenido").getByRole("alert")).toContainText(
      "No se ha podido exportar",
    );
    await expect(page.getByLabel("Desde")).toHaveValue("2026-12-31");
    await expect(page.getByRole("radio", { name: /^Informe PDF/ })).toBeChecked();
    await expect(page.getByRole("checkbox", { name: "Sin categoría" })).toBeChecked();
  });

  test("exporta la selección de la tabla de facturas", async ({ page }) => {
    test.setTimeout(90_000);
    await confirmedInvoice(page);
    await page.goto("/facturas");
    await waitForHydration(
      page,
      'button[aria-label="Seleccionar todas las facturas de esta página"]',
    );
    await page
      .getByRole("checkbox", { name: "Seleccionar todas las facturas de esta página" })
      .check();
    const bar = page.getByRole("region", { name: "Acciones con las facturas seleccionadas" });
    await bar.getByRole("button", { name: "Exportar" }).click();
    const json = await download(page, () => page.getByRole("menuitem", { name: "JSON" }).click());
    expect(json.name).toMatch(/\.json$/);
    const body = JSON.parse(json.data.toString("utf-8"));
    expect(body.count).toBe(1);
    expect(body.filters["Selección"]).toBe("1 factura(s) elegidas en la tabla");
    expect(body.invoices[0]).toMatchObject({
      status: "validated",
      total: "145.20",
      supplier: { name: "Papelería Ejemplo S.L." },
    });
  });
});
