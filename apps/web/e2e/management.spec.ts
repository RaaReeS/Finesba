import path from "node:path";

import { expect, type Page, test } from "@playwright/test";

import { registerAndConfirm } from "./support/users";

// Requiere el API y el worker en marcha: la factura de ejemplo se lee y se confirma.
const PDF = path.join(__dirname, "fixtures", "factura-ejemplo.pdf");
const BLANK = path.join(__dirname, "fixtures", "en-blanco.png");
const SUPPLIER = "Papelería Ejemplo S.L.";

async function waitForHydration(page: Page, selector: string) {
  await page.waitForFunction((sel) => {
    const el = document.querySelector(sel);
    return !!el && Object.keys(el).some((key) => key.startsWith("__reactProps"));
  }, selector);
}

/** Registra un usuario, sube la factura de ejemplo y la confirma. */
async function confirmedInvoice(page: Page) {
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

function table(page: Page) {
  return page.getByRole("table");
}

test.describe("Gestión de facturas, proveedores y categorías (requiere el worker)", () => {
  test("listado: búsqueda, filtros por URL y acciones en lote", async ({ page }) => {
    await confirmedInvoice(page);
    await page.goto("/facturas");
    await expect(page.getByRole("heading", { level: 1, name: "Facturas" })).toBeVisible();
    const row = table(page).getByRole("row").filter({ hasText: SUPPLIER });
    await expect(row).toContainText("145,20");
    await expect(row).toContainText("Confirmada");
    await expect(row).toContainText("Pendiente");

    // Búsqueda (se aplica al dejar de escribir y queda en la URL).
    await waitForHydration(page, 'input[aria-label="Buscar facturas"]');
    const search = page.getByLabel("Buscar facturas");
    await search.fill("no-existe-xyz");
    await expect(page).toHaveURL(/q=no-existe-xyz/);
    await expect(page.getByText("Ninguna factura coincide con los filtros")).toBeVisible();
    await page.getByRole("link", { name: "Limpiar filtros" }).first().click();
    await expect(page).toHaveURL(/\/facturas$/);
    await expect(search).toHaveValue("");
    await search.fill("papeler");
    await expect(page).toHaveURL(/q=papeler/);
    await expect(row).toBeVisible();

    // Filtro por estado desde la URL; los valores desconocidos se ignoran.
    await page.goto("/facturas?estado=needs_review");
    await expect(page.getByText("Ninguna factura coincide con los filtros")).toBeVisible();
    await page.goto("/facturas?estado=inventado&pagina=-3");
    await expect(row).toBeVisible();

    // Lote: añadir etiqueta y marcar como pagada.
    await waitForHydration(page, 'button[aria-label^="Seleccionar Papelería"]');
    await row.getByRole("checkbox", { name: `Seleccionar ${SUPPLIER}` }).check();
    const bulk = page.getByRole("region", { name: "Acciones con las facturas seleccionadas" });
    await expect(bulk).toContainText("1 seleccionada");
    await bulk.getByRole("button", { name: "Etiqueta" }).click();
    await page.getByLabel("Etiqueta", { exact: true }).fill("Proyecto-A");
    await page.getByRole("button", { name: "Añadir" }).click();
    await expect(page.getByText("1 factura actualizada.")).toBeVisible();
    await expect(row).toContainText("proyecto-a");

    await row.getByRole("checkbox", { name: `Seleccionar ${SUPPLIER}` }).check();
    await bulk.getByRole("button", { name: "Pago" }).click();
    await page.getByRole("button", { name: "Marcar como pagadas" }).click();
    await expect(row).toContainText("Pagada");

    // Menú de la fila: original disponible; una factura confirmada no se elimina.
    await row.getByRole("button", { name: `Acciones de ${SUPPLIER}` }).click();
    const menu = page.getByRole("menu");
    await expect(menu.getByRole("menuitem", { name: "Descargar el original" })).toHaveAttribute(
      "href",
      /\/api\/documentos\/[0-9a-f-]{36}\/archivo\?descargar=1$/,
    );
    await expect(menu.getByRole("menuitem", { name: "Eliminar" })).toHaveCount(0);
    await page.keyboard.press("Escape");

    await page.goto("/facturas?pago=paid&etiqueta=proyecto-a");
    await expect(row).toBeVisible();
    await page.goto("/facturas?pago=overdue");
    await expect(page.getByText("Ninguna factura coincide con los filtros")).toBeVisible();
  });

  test("una factura sin confirmar se elimina desde la tabla", async ({ page }) => {
    await registerAndConfirm(page);
    await page.goto("/facturas/subir");
    await waitForHydration(page, 'input[aria-label="Seleccionar facturas"]');
    await page.getByLabel("Seleccionar facturas").setInputFiles(BLANK);
    await expect(page.getByRole("row").filter({ hasText: "en-blanco.png" })).toContainText(
      /Error al procesar/,
      { timeout: 30_000 },
    );

    await page.goto("/facturas");
    const row = table(page).getByRole("row").filter({ hasText: "en-blanco.png" });
    await expect(row).toContainText("Error al procesar");
    await waitForHydration(page, 'button[aria-label^="Acciones de"]');
    await row.getByRole("button", { name: "Acciones de en-blanco.png" }).click();
    await page.getByRole("menuitem", { name: "Eliminar" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Eliminar" }).click();
    await expect(page.getByText("Factura eliminada.")).toBeVisible();
    await expect(page.getByText("Todavía no tienes facturas")).toBeVisible();
  });

  test("detalles de la factura: etiquetas, notas, pago e historial", async ({ page }) => {
    await confirmedInvoice(page);
    const details = page.getByRole("form", { name: "Organización y pago" });
    await waitForHydration(page, "textarea");
    await details.getByLabel("Etiquetas").fill("oficina");
    await details.getByLabel("Etiquetas").press("Enter");
    await expect(details.getByRole("list", { name: "Etiquetas de la factura" })).toContainText(
      "oficina",
    );
    await details.getByLabel("Notas internas").fill("Pagar por transferencia.");
    await details.getByLabel("Pagada").check();
    // (Una fecha futura la rechaza el API: lo cubren las pruebas de integración.)
    await details.getByLabel("Fecha de pago").fill("2026-11-20");
    await details.getByRole("button", { name: "Guardar detalles" }).click();
    await expect(page.getByText("Detalles guardados.")).toBeVisible();

    const history = page.getByRole("region", { name: "Historial" });
    await expect(history).toContainText("Datos de organización actualizados");
    await expect(history).toContainText("Pagada el 20/11/2026.");
    await expect(history).toContainText("Factura confirmada");
    // Las notas no se copian al historial.
    await expect(history).not.toContainText("transferencia");

    // Tras recargar, los datos siguen ahí.
    await page.reload();
    await expect(details.getByLabel("Notas internas")).toHaveValue("Pagar por transferencia.");
    await expect(details.getByLabel("Pagada")).toBeChecked();
  });

  test("proveedores: ficha, edición, alta y duplicados", async ({ page }) => {
    await confirmedInvoice(page);
    await page.goto("/proveedores");
    const row = table(page).getByRole("row").filter({ hasText: SUPPLIER });
    await expect(row).toContainText("145,20");
    await row.getByRole("link", { name: SUPPLIER }).click();
    await expect(page.getByRole("heading", { level: 1, name: SUPPLIER })).toBeVisible();
    await expect(page.getByText("Facturas confirmadas", { exact: true })).toBeVisible();

    const form = page.getByRole("form", { name: "Datos del proveedor" });
    await waitForHydration(page, "textarea");
    // «a@b» lo acepta el navegador, pero el API exige un dominio con punto.
    await form.getByLabel("Correo electrónico").fill("a@b");
    await form.getByRole("button", { name: "Guardar cambios" }).click();
    await expect(form.getByText("Correo electrónico no válido.")).toBeVisible();
    await form.getByLabel("Correo electrónico").fill("facturas@papeleria.example");
    await form.getByRole("button", { name: "Guardar cambios" }).click();
    await expect(page.getByText("Proveedor guardado.")).toBeVisible();
    const taxId = await form.getByLabel("NIF/CIF").inputValue();

    await page.getByRole("link", { name: "Ver sus facturas" }).click();
    await expect(page).toHaveURL(/\/facturas\?proveedor=/);
    await expect(page.getByText(`Proveedor: ${SUPPLIER}`)).toBeVisible();

    // Alta manual con un NIF que ya existe → enlace al existente.
    await page.goto("/proveedores");
    await waitForHydration(page, "main button");
    await page.getByRole("button", { name: "Nuevo proveedor" }).click();
    const sheet = page.getByRole("dialog");
    await sheet.getByLabel("Nombre o razón social").fill("Copia");
    await sheet.getByLabel("NIF/CIF").fill(taxId);
    await sheet.getByRole("button", { name: "Crear proveedor" }).click();
    await expect(sheet.getByText("Ya tienes un proveedor con ese NIF/CIF.")).toBeVisible();
    await expect(sheet.getByRole("link", { name: "Abrir ese proveedor" })).toBeVisible();

    await sheet.getByLabel("NIF/CIF").fill("");
    await sheet.getByLabel("Nombre o razón social").fill("Gestoría Nueva");
    await sheet.getByRole("button", { name: "Crear proveedor" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Gestoría Nueva" })).toBeVisible();

    // Eliminar: las facturas no se tocan.
    await page.getByRole("button", { name: "Eliminar proveedor" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Eliminar" }).click();
    await expect(page).toHaveURL(/\/proveedores$/);
    await expect(page.getByText("Proveedor eliminado. Sus facturas se conservan.")).toBeVisible();
    await expect(table(page)).not.toContainText("Gestoría Nueva");
  });

  test("categorías: crear, duplicado, renombrar y borrar", async ({ page }) => {
    await registerAndConfirm(page);
    await page.goto("/categorias");
    await expect(page.getByRole("heading", { name: "Categorías comunes" })).toBeVisible();
    // Las comunes no se pueden editar.
    await expect(page.getByRole("button", { name: /^Editar la categoría/ })).toHaveCount(0);

    await waitForHydration(page, 'form[aria-label="Nueva categoría"] input');
    const create = page.getByRole("form", { name: "Nueva categoría" });
    await create.getByLabel("Nueva categoría").fill("Formación");
    await create.getByRole("button", { name: "Crear categoría" }).click();
    await expect(page.getByText("Categoría creada.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Tus categorías" })).toBeVisible();

    await create.getByLabel("Nueva categoría").fill("formación");
    await create.getByRole("button", { name: "Crear categoría" }).click();
    await expect(create.getByText(/Ya existe una categoría/)).toBeVisible();

    await page.getByRole("button", { name: "Editar la categoría Formación" }).click();
    const edit = page.getByRole("form", { name: "Editar Formación" });
    await edit.getByLabel("Nombre").fill("Cursos");
    await edit.getByRole("button", { name: "Guardar" }).click();
    await expect(page.getByText("Categoría guardada.")).toBeVisible();

    await page.getByRole("button", { name: "Eliminar la categoría Cursos" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Eliminar" }).click();
    await expect(page.getByText("Categoría eliminada.")).toBeVisible();
    await expect(page.getByText("Aún no has creado ninguna categoría propia.")).toBeVisible();
  });
});
