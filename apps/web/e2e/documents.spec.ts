import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { registerAndConfirm } from "./support/users";

const FIXTURES = path.join(__dirname, "fixtures");
const PDF = path.join(FIXTURES, "factura-ejemplo.pdf");
const PNG = path.join(FIXTURES, "ticket-ejemplo.png");
// Imagen en blanco: siempre falla (sin texto legible o, si el servidor no tiene OCR,
// porque el OCR no está disponible). Sirve para probar el error y el reintento.
const BLANK = path.join(FIXTURES, "en-blanco.png");

async function openUploads(page: Page) {
  await registerAndConfirm(page);
  await page.goto("/facturas/subir");
  await expect(page.getByRole("heading", { level: 1, name: "Subir facturas" })).toBeVisible();
}

function fileInput(page: Page) {
  return page.getByLabel("Seleccionar facturas");
}

function historyRow(page: Page, filename: string) {
  return page
    .getByRole("region", { name: "Historial de subidas" })
    .getByRole("row")
    .filter({ hasText: filename });
}

test.describe("Subida de documentos", () => {
  test("sube varias facturas a la vez y aparecen en el historial en cola", async ({ page }) => {
    await openUploads(page);
    await expect(page.getByText("Aún no has subido documentos")).toBeVisible();

    await fileInput(page).setInputFiles([PDF, PNG]);
    await expect(page.getByText("2 de 2 subidos")).toBeVisible();
    await expect(page.getByText("2 documentos subidos.")).toBeVisible();

    const pdfRow = historyRow(page, "factura-ejemplo.pdf");
    await expect(pdfRow).toContainText("PDF · 1 página");
    // Si el worker está en marcha puede haberlo procesado ya.
    await expect(pdfRow).toContainText(/En cola|Procesando|Pendiente de revisión/);
    await expect(historyRow(page, "ticket-ejemplo.png")).toContainText("PNG");
  });

  test("rechaza archivos no válidos en el navegador y en el servidor", async ({ page }) => {
    await openUploads(page);
    await fileInput(page).setInputFiles([
      // Lo rechaza el navegador (extensión) sin llegar a enviarlo.
      { name: "notas.txt", mimeType: "text/plain", buffer: Buffer.from("hola") },
      // Tiene extensión válida: solo el servidor descubre que es una imagen PNG.
      { name: "renombrada.pdf", mimeType: "application/pdf", buffer: readFileSync(PNG) },
    ]);
    const session = page.getByRole("region", { name: "Esta sesión" });
    await expect(session.getByRole("listitem").filter({ hasText: "notas.txt" })).toContainText(
      "Formato no admitido",
    );
    await expect(session.getByRole("listitem").filter({ hasText: "renombrada.pdf" })).toContainText(
      "El contenido del archivo no corresponde a su extensión.",
    );
    await expect(page.getByText("Aún no has subido documentos")).toBeVisible();
  });

  test("avisa al subir un archivo repetido", async ({ page }) => {
    await openUploads(page);
    await fileInput(page).setInputFiles(PDF);
    await expect(page.getByText("1 de 1 subidos")).toBeVisible();
    await fileInput(page).setInputFiles(PDF);
    await expect(page.getByText("Ya habías subido este mismo archivo")).toBeVisible();
  });

  test("abre y descarga el documento con una URL firmada temporal", async ({ page }) => {
    await openUploads(page);
    await fileInput(page).setInputFiles(PDF);
    const row = historyRow(page, "factura-ejemplo.pdf");
    await expect(row).toBeVisible();

    const href = await row.getByRole("link", { name: /^Abrir/ }).getAttribute("href");
    expect(href).toMatch(/^\/api\/documentos\/[0-9a-f-]{36}\/archivo$/);
    const redirect = await page.request.get(href!, { maxRedirects: 0 });
    expect(redirect.status()).toBe(302);
    const signed = redirect.headers()["location"]!;
    expect(signed).toContain("/storage/v1/object/sign/documents/");
    expect(signed).toContain("token=");
    const file = await page.request.get(signed);
    expect(file.headers()["content-type"]).toBe("application/pdf");
    expect(Buffer.compare(await file.body(), readFileSync(PDF))).toBe(0);

    const downloadPromise = page.waitForEvent("download");
    await row.getByRole("link", { name: /^Descargar/ }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe("factura-ejemplo.pdf");
  });

  test("elimina un documento tras confirmarlo", async ({ page }) => {
    await openUploads(page);
    await fileInput(page).setInputFiles(PDF);
    const row = historyRow(page, "factura-ejemplo.pdf");
    await row.getByRole("button", { name: "Eliminar factura-ejemplo.pdf" }).click();
    const dialog = page.getByRole("alertdialog");
    await expect(dialog).toContainText("«factura-ejemplo.pdf»");
    await dialog.getByRole("button", { name: "Eliminar" }).click();
    await expect(page.getByText("Documento eliminado.")).toBeVisible();
    await expect(page.getByText("Aún no has subido documentos")).toBeVisible();
  });

  test("otra cuenta no puede abrir el documento", async ({ page, browser }) => {
    await openUploads(page);
    await fileInput(page).setInputFiles(PDF);
    const href = await historyRow(page, "factura-ejemplo.pdf")
      .getByRole("link", { name: /^Abrir/ })
      .getAttribute("href");

    const other = await browser.newContext();
    const otherPage = await other.newPage();
    await registerAndConfirm(otherPage);
    const response = await otherPage.request.get(href!, { maxRedirects: 0 });
    expect(response.status()).toBe(404);
    await other.close();
  });

  test("la subida rechaza peticiones de otros orígenes (CSRF)", async ({ page }) => {
    await registerAndConfirm(page);
    const response = await page.request.post("/api/documentos", {
      headers: { Origin: "https://sitio-ajeno.example", "X-Filename": "f.pdf" },
      data: readFileSync(PDF),
    });
    expect(response.status()).toBe(403);
  });

  test.describe("procesamiento (requiere el worker en marcha)", () => {
    test("extrae los datos de una factura digital", async ({ page }) => {
      await openUploads(page);
      await fileInput(page).setInputFiles([PDF]);
      const row = historyRow(page, "factura-ejemplo.pdf");
      // El historial se actualiza solo mientras hay documentos en cola.
      await expect(row).toContainText("Pendiente de revisión", { timeout: 30_000 });
      await expect(row).toContainText("Papelería Ejemplo S.L. · Nº 2026-0147 · 03/11/2026");
      await expect(row).toContainText("145,20 €");
    });

    test("muestra el error y permite reintentar", async ({ page }) => {
      await openUploads(page);
      await fileInput(page).setInputFiles([BLANK]);
      const row = historyRow(page, "en-blanco.png");
      await expect(row).toContainText("Error al procesar", { timeout: 30_000 });
      await expect(row).toContainText(/No se ha encontrado texto legible|OCR\) no está disponible/);

      await row.getByRole("button", { name: "Volver a procesar en-blanco.png" }).click();
      await expect(page.getByText("Documento en cola de nuevo.")).toBeVisible();
      // Vuelve a fallar (la imagen sigue en blanco), pero se ha procesado otra vez.
      await expect(row).toContainText("Error al procesar", { timeout: 30_000 });
    });
  });
});
