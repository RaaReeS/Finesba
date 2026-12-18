import { expect, type Page, test } from "@playwright/test";

import { confirmedInvoice } from "./support/invoices";

/** Recoge las infracciones de la CSP y los errores de JavaScript de la página. */
function watchViolations(page: Page) {
  const problems: string[] = [];
  page.on("console", (msg) => {
    if (/Content Security Policy|Refused to/i.test(msg.text())) problems.push(msg.text());
  });
  page.on("pageerror", (err) => problems.push(err.message));
  return problems;
}

test.describe("seguridad", () => {
  test("cabeceras de seguridad y CSP sin bloqueos en la landing y el acceso", async ({ page }) => {
    const problems = watchViolations(page);
    const res = await page.goto("/");
    const headers = res?.headers() ?? {};
    const csp = headers["content-security-policy"] ?? "";
    expect(csp).toContain("default-src 'self'");
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("object-src 'none'");
    expect(csp).not.toContain("unsafe-eval"); // solo en desarrollo
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["x-powered-by"]).toBeUndefined();
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

    await page.goto("/iniciar-sesion");
    await expect(page.getByRole("button", { name: "Iniciar sesión" })).toBeVisible();
    expect(problems).toEqual([]);

    // La CSP está activa: un recurso de otro origen se bloquea (sin llegar a pedirse).
    await page.evaluate(() => {
      const img = document.createElement("img");
      img.src = "https://recurso-externo.invalid/x.png";
      document.body.append(img);
    });
    await expect.poll(() => problems.some((p) => p.includes("img-src"))).toBe(true);
  });

  test("la aplicación funciona con la CSP: panel, revisión, asistente y exportación", async ({
    page,
  }) => {
    test.setTimeout(90_000);
    const problems = watchViolations(page);
    const review = await confirmedInvoice(page);

    // Imágenes de página del documento (servidas por este mismo servidor).
    await page.goto(review);
    await expect(page.getByRole("img", { name: /Página 1/ }).first()).toBeVisible();

    await page.goto("/panel?periodo=personalizado&desde=2026-11-01&hasta=2026-11-30");
    await expect(page.getByRole("heading", { level: 1, name: /^Hola/ })).toBeVisible();
    await expect(page.getByText("Del 01/11/2026 al 30/11/2026.")).toBeVisible();

    await page.goto("/asistente");
    await page.getByRole("button", { name: "¿Qué facturas tengo pendientes de pago?" }).click();
    await expect(page.getByText(/Tienes 1 factura pendiente/)).toBeVisible();

    for (const path of ["/facturas", "/proveedores", "/exportar", "/cuenta"]) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    }
    expect(problems).toEqual([]);
  });
});
