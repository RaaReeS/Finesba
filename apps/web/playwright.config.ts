import { defineConfig, devices } from "@playwright/test";

/**
 * Tests end-to-end. Arrancan el frontend automáticamente; la API debe estar
 * en marcha por separado (ver README) para los tests que dependen de ella.
 */
const PORT = Number(process.env.E2E_PORT ?? 3000);

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: `http://localhost:${PORT}`,
    locale: "es-ES",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `pnpm start --port ${PORT}`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    // Las redirecciones del servidor deben volver al puerto que se está probando.
    env: { SITE_URL: process.env.SITE_URL ?? `http://localhost:${PORT}` },
    timeout: 120_000,
  },
});
