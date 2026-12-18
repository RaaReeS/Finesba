import path from "node:path";

import { expect, test } from "@playwright/test";

import { waitForHydration } from "./support/invoices";
import { registerAndConfirm } from "./support/users";

const PDF = path.join(__dirname, "fixtures", "factura-ejemplo.pdf");

/*
 * El API de las pruebas tiene configurado un OpenAI FALSO que apunta a un puerto
 * cerrado (ver README y ci.yml): se prueba el flujo completo sin enviar nada fuera.
 */
test.describe("lectura con IA", () => {
  test("por defecto, reglas; un proveedor externo exige consentimiento y, si falla, se usan reglas", async ({
    page,
  }) => {
    test.setTimeout(90_000);
    await registerAndConfirm(page);
    await page.goto("/cuenta");
    const section = page.getByRole("region", { name: "Lectura de facturas" });
    await waitForHydration(page, 'input[name="proveedor-ia"]');
    await expect(section.getByRole("radio", { name: /^Reglas \(incluido\)/ })).toBeChecked();
    await expect(section.getByRole("radio", { name: /^Google Gemini/ })).toBeDisabled();
    await expect(section).toContainText("No está configurado en este servidor.");

    await section.getByRole("radio", { name: /^OpenAI/ }).check();
    await expect(section).toContainText("Se envía a OpenAI el texto");
    const save = section.getByRole("button", { name: "Guardar" });
    await expect(save).toBeDisabled(); // sin consentimiento no se puede guardar
    await section.getByRole("checkbox", { name: /Acepto que el texto/ }).check();
    await save.click();
    await expect(page.getByText("Las próximas facturas se leerán con OpenAI.")).toBeVisible();
    await page.reload();
    await expect(section.getByRole("radio", { name: /^OpenAI.*En uso/ })).toBeChecked();

    // El «OpenAI» de las pruebas no responde: la factura se lee con reglas y se avisa.
    await page.goto("/facturas/subir");
    await waitForHydration(page, 'input[aria-label="Seleccionar facturas"]');
    await page.getByLabel("Seleccionar facturas").setInputFiles(PDF);
    const row = page
      .getByRole("region", { name: "Historial de subidas" })
      .getByRole("row")
      .filter({ hasText: "factura-ejemplo.pdf" });
    await expect(row).toContainText(/Pendiente de revisión/, { timeout: 30_000 });
    await row.getByRole("link", { name: /^Revisar/ }).click();
    await expect(page.getByText("Leída con el texto del PDF y reglas")).toBeVisible();
    await expect(
      page.getByText("Elegiste OpenAI, pero el servicio no respondió: se ha leído con reglas."),
    ).toBeVisible();

    // Volver a reglas retira el consentimiento.
    await page.goto("/cuenta");
    await waitForHydration(page, 'input[name="proveedor-ia"]');
    await section.getByRole("radio", { name: /^Reglas/ }).check();
    await section.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByText("Preferencia guardada.")).toBeVisible();
    await page.reload();
    await expect(section.getByRole("radio", { name: /^Reglas.*En uso/ })).toBeChecked();
  });
});
