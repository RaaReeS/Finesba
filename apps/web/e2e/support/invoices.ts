import path from "node:path";

import { expect, type Page } from "@playwright/test";

import { registerAndConfirm } from "./users";

const PDF = path.join(__dirname, "..", "fixtures", "factura-ejemplo.pdf");

export async function waitForHydration(page: Page, selector: string) {
  await page.waitForFunction((sel) => {
    const el = document.querySelector(sel);
    return !!el && Object.keys(el).some((key) => key.startsWith("__reactProps"));
  }, selector);
}

/** Registra un usuario, sube la factura de ejemplo y la confirma. */
export async function confirmedInvoice(page: Page) {
  await registerAndConfirm(page);
  await page.goto("/facturas/subir");
  await waitForHydration(page, 'input[aria-label="Seleccionar facturas"]');
  await page.getByLabel("Seleccionar facturas").setInputFiles(PDF);
  const row = page
    .getByRole("region", { name: "Historial de subidas" })
    .getByRole("row")
    .filter({ hasText: "factura-ejemplo.pdf" });
  await expect(row).toContainText(/Pendiente de revisión/, { timeout: 30_000 });
  await row.getByRole("link", { name: /^Revisar/ }).click();
  await expect(page).toHaveURL(/\/facturas\/[0-9a-f-]{36}\/revisar$/);

  // La línea de IVA se lee sin base: se acepta la sugerencia y se confirma.
  const checks = page.getByRole("region", { name: "Comprobaciones" });
  await checks.getByRole("button", { name: "Usar 120,00" }).click();
  await expect(checks).not.toContainText("línea de impuesto 1");
  const ack = page.getByLabel(/He revisado/);
  if (await ack.isVisible()) await ack.check();
  await page.getByRole("button", { name: "Confirmar factura" }).click();
  await expect(page.getByText(/^Confirmada el/)).toBeVisible();
  return page.url();
}
