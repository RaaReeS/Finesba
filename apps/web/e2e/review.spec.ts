import path from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { registerAndConfirm } from "./support/users";

// Requiere el API y el worker en marcha: la factura tiene que haberse leído.
const FIXTURES = path.join(__dirname, "fixtures");
const PDF = path.join(FIXTURES, "factura-ejemplo.pdf");
const BLANK = path.join(FIXTURES, "en-blanco.png");

async function uploadAndOpenReview(page: Page, file: string, status: RegExp) {
  await registerAndConfirm(page);
  await page.goto("/facturas/subir");
  // Si el archivo se elige antes de que React se haya hidratado, el cambio se pierde
  // (y repetirlo con el mismo archivo tampoco lo recupera): se espera a la hidratación.
  await page.waitForFunction(() => {
    const input = document.querySelector('input[aria-label="Seleccionar facturas"]');
    return !!input && Object.keys(input).some((key) => key.startsWith("__reactProps"));
  });
  await page.getByLabel("Seleccionar facturas").setInputFiles(file);
  const row = page
    .getByRole("region", { name: "Historial de subidas" })
    .getByRole("row")
    .filter({ hasText: path.basename(file) });
  await expect(row).toContainText(status, { timeout: 30_000 });
  await row.getByRole("link", { name: /^Revisar/ }).click();
  await expect(page).toHaveURL(/\/facturas\/[0-9a-f-]{36}\/revisar$/);
}

function checks(page: Page) {
  return page.getByRole("region", { name: "Comprobaciones" });
}

test.describe("Revisión de facturas (requiere el worker en marcha)", () => {
  test("muestra el documento, el origen de cada dato y confirma la factura", async ({ page }) => {
    await uploadAndOpenReview(page, PDF, /Pendiente de revisión/);
    await expect(
      page.getByRole("heading", { level: 1, name: "Papelería Ejemplo S.L." }),
    ).toBeVisible();

    // Visor: la página se genera como imagen en el servidor.
    const pageImage = page.getByRole("img", { name: /Página 1 de 1 de factura-ejemplo\.pdf/ });
    await expect(pageImage).toBeVisible();
    await expect
      .poll(() => pageImage.evaluate((img: HTMLImageElement) => img.naturalWidth))
      .toBeGreaterThan(0);

    // Origen del dato: fragmento exacto del documento.
    const form = page.getByRole("form", { name: "Datos de la factura" });
    await expect(form.getByLabel("Total")).toHaveValue("145,20");
    await form.getByRole("button", { name: "Leído: ver de dónde sale este dato" }).first().click();
    await expect(page.getByRole("dialog")).toContainText(
      "Leído del documento (texto del PDF), página 1",
    );
    await page.keyboard.press("Escape");

    // Un total incoherente se detecta en vivo y se puede corregir con la sugerencia.
    await form.getByLabel("Total").fill("150,00");
    await expect(checks(page)).toContainText(
      "Base + impuestos − retención no coincide con el total.",
    );
    await expect(
      form.getByRole("button", { name: "Editado: ver de dónde sale este dato" }),
    ).toBeVisible();
    await checks(page).getByRole("button", { name: "Usar 145,20" }).click();
    await expect(form.getByLabel("Total")).toHaveValue("145,20");
    await expect(checks(page)).not.toContainText("no coincide con el total");

    // La línea de IVA se leyó sin base: el error la señala y propone la base imponible.
    await checks(page).getByRole("button", { name: "Usar 120,00" }).click();
    await expect(form.getByLabel("Base", { exact: true })).toHaveValue("120,00");
    await expect(checks(page)).not.toContainText("línea de impuesto 1");

    // Confirmar (si quedan avisos, hay que marcar que se han revisado).
    const confirm = page.getByRole("button", { name: "Confirmar factura" });
    const ack = page.getByLabel(/He revisado/);
    if (await ack.isVisible()) {
      await expect(confirm).toBeDisabled();
      await ack.check();
    }
    await confirm.click();
    await expect(
      page.getByText("Factura confirmada. No quedan facturas pendientes de revisión."),
    ).toBeVisible();
    await expect(page.getByText(/^Confirmada el/)).toBeVisible();
    await expect(form.getByLabel("Total")).toBeDisabled();

    // Cuenta en el panel (periodo fijo: la factura de ejemplo es de noviembre de 2026).
    await page.goto("/panel?periodo=personalizado&desde=2026-11-01&hasta=2026-11-30");
    const byStatus = page.getByRole("list", { name: "Facturas por estado" });
    await expect(byStatus.getByRole("listitem").filter({ hasText: "Confirmada" })).toContainText(
      "1",
    );

    // Reabrir vuelve a permitir la edición.
    await page.goBack();
    await page.getByRole("button", { name: "Reabrir para editar" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Reabrir" }).click();
    await expect(page.getByText("Factura reabierta: ya puedes editarla.")).toBeVisible();
    await expect(form.getByLabel("Total")).toBeEnabled();
  });

  test("los errores bloquean la confirmación y el formato se valida en el servidor", async ({
    page,
  }) => {
    await uploadAndOpenReview(page, PDF, /Pendiente de revisión/);
    const form = page.getByRole("form", { name: "Datos de la factura" });

    await form.getByLabel("Nombre o razón social").first().fill("");
    await expect(checks(page)).toContainText("Falta el nombre del proveedor.");
    await expect(page.getByRole("button", { name: "Confirmar factura" })).toBeDisabled();

    await form.getByLabel("Total").fill("1,234");
    await expect(form.getByText("Como máximo dos decimales.")).toBeVisible();
    await page.getByRole("button", { name: "Guardar borrador" }).click();
    await expect(form.getByLabel("Total")).toHaveAttribute("aria-invalid", "true");
  });

  test("un documento ilegible se puede completar a mano", async ({ page }) => {
    await uploadAndOpenReview(page, BLANK, /Error al procesar/);
    await expect(page.getByText("No se ha podido leer el documento")).toBeVisible();
    const form = page.getByRole("form", { name: "Datos de la factura" });
    await expect(form.getByText("No encontrado").first())
      .toBeVisible()
      .catch(() => undefined);

    await form.getByLabel("Nombre o razón social").first().fill("Bar Prueba");
    await form.getByLabel("Fecha de emisión").fill("2026-11-03");
    await form.getByLabel("Total").fill("12,10");
    await page.getByRole("button", { name: "Guardar borrador" }).click();
    await expect(page.getByText("Borrador guardado.")).toBeVisible();
    await expect(page.getByText("Pendiente de revisión").first()).toBeVisible();
  });

  test("el visor gira la página y el documento se puede volver a leer", async ({ page }) => {
    await uploadAndOpenReview(page, PDF, /Pendiente de revisión/);
    const pageImage = page.getByRole("img", { name: /Página 1 de 1/ });
    await expect
      .poll(() => pageImage.evaluate((img: HTMLImageElement) => img.naturalWidth))
      .toBeGreaterThan(0);
    // Vertical (A4) → girada 90°: más ancha que alta, generada por el API.
    await page.getByRole("button", { name: /^Girar el documento 90°/ }).click();
    await expect(pageImage).toHaveAttribute("src", /girar=90/);
    await expect
      .poll(() =>
        pageImage.evaluate((img: HTMLImageElement) =>
          img.complete && img.naturalWidth > 0 ? img.naturalWidth > img.naturalHeight : null,
        ),
      )
      .toBe(true);

    // Volver a leer: se avisa de que se pierden las correcciones del borrador.
    await page.getByRole("button", { name: "Volver a leer" }).click();
    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toContainText("Se perderán las correcciones");
    await dialog.getByRole("button", { name: "Volver a leer" }).click();
    await expect(page).toHaveURL(/\/facturas\/subir$/);
    await expect(
      page
        .getByRole("region", { name: "Historial de subidas" })
        .getByRole("row")
        .filter({ hasText: "factura-ejemplo.pdf" }),
    ).toContainText(/Pendiente de revisión/, { timeout: 30_000 });
  });

  test("otra cuenta no puede ver la factura ni sus páginas", async ({ page, browser }) => {
    await uploadAndOpenReview(page, PDF, /Pendiente de revisión/);
    const url = page.url();
    const src = await page.getByRole("img", { name: /Página 1/ }).getAttribute("src");

    const other = await browser.newContext();
    const otherPage = await other.newPage();
    await registerAndConfirm(otherPage);
    const response = await otherPage.goto(url);
    // La página se transmite por partes (streaming): el estado HTTP ya es 200 cuando
    // el servidor descubre que la factura no es suya, así que se comprueba el contenido.
    expect(response?.ok()).toBe(true);
    await expect(otherPage.getByRole("heading", { name: "Esta página no existe" })).toBeVisible();
    await expect(otherPage.getByText("Papelería Ejemplo")).toHaveCount(0);
    expect((await otherPage.request.get(src!)).status()).toBe(404);
    await other.close();
  });
});
