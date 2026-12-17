/**
 * Lee los correos que Supabase local envía a Mailpit (bandeja de pruebas).
 * Permite probar de verdad la verificación de correo y la recuperación de contraseña.
 */
const MAILPIT_URL = process.env.MAILPIT_URL ?? "http://127.0.0.1:55324";

type MailpitSearch = { messages: { ID: string; Subject: string }[] };
type MailpitMessage = { HTML: string };

export async function waitForEmailLink(
  to: string,
  subjectIncludes: string,
  timeoutMs = 15_000,
): Promise<string> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    const search = (await fetch(
      `${MAILPIT_URL}/api/v1/search?query=${encodeURIComponent(`to:"${to}"`)}`,
    ).then((r) => r.json())) as MailpitSearch;
    const message = search.messages.find((m) => m.Subject.includes(subjectIncludes));
    if (message) {
      const detail = (await fetch(`${MAILPIT_URL}/api/v1/message/${message.ID}`).then((r) =>
        r.json(),
      )) as MailpitMessage;
      const href = /href="([^"]*\/auth\/confirm[^"]*)"/.exec(detail.HTML)?.[1];
      if (!href) throw new Error("El correo no contiene un enlace de confirmación");
      // Solo la ruta: el enlace lleva la URL del sitio configurada en Supabase y
      // los tests pueden ejecutarse contra otro puerto (page.goto usa baseURL).
      const url = new URL(href.replaceAll("&amp;", "&"));
      return url.pathname + url.search;
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`No ha llegado el correo «${subjectIncludes}» a ${to}`);
}
