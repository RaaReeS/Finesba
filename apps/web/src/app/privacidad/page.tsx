import type { Metadata } from "next";
import Link from "next/link";

import { Logo } from "@/components/brand/logo";

export const metadata: Metadata = { title: "Privacidad" };

/**
 * Descripción del tratamiento de datos tal como está implementado hoy.
 * No sustituye a un texto legal revisado: antes de comercializar Finesba hay
 * que completarlo con el responsable del tratamiento, la base jurídica y los
 * encargados, con asesoramiento profesional.
 */
export default function PrivacyPage() {
  return (
    <div className="mx-auto max-w-2xl px-6 py-12">
      <Link href="/" aria-label="Finesba, ir al inicio">
        <Logo />
      </Link>
      <article className="mt-10 grid gap-6 text-sm leading-relaxed text-muted-foreground [&_h2]:text-base [&_h2]:font-medium [&_h2]:text-foreground">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Privacidad</h1>
        <p>
          Finesba es un proyecto en desarrollo. Esta página describe qué datos trata la aplicación y
          cómo, según su implementación actual. No constituye una declaración de cumplimiento
          normativo.
        </p>
        <section className="grid gap-2">
          <h2>Qué datos guardamos</h2>
          <p>
            Tu correo electrónico, tu nombre, tus preferencias y las facturas que subas junto con
            los datos extraídos de ellas. Las facturas pueden contener datos personales de terceros.
          </p>
        </section>
        <section className="grid gap-2">
          <h2>Quién puede verlos</h2>
          <p>
            Solo tú y los miembros de los espacios de trabajo a los que pertenezcas. El aislamiento
            se aplica tanto en el servidor como en la base de datos. Los documentos se guardan en un
            almacenamiento privado y solo se accede a ellos mediante enlaces temporales.
          </p>
        </section>
        <section className="grid gap-2">
          <h2>Servicios de terceros</h2>
          <p>
            Por defecto, las facturas se procesan sin enviarlas a ningún servicio externo de
            inteligencia artificial. Si en el futuro activas un proveedor externo, se te pedirá
            consentimiento explícito antes de enviar ningún documento.
          </p>
        </section>
        <section className="grid gap-2">
          <h2>Eliminar tus datos</h2>
          <p>
            Puedes eliminar tu cuenta en cualquier momento desde «Mi cuenta». Se borran tu perfil y
            todos los datos de tus espacios de trabajo no compartidos.
          </p>
        </section>
      </article>
    </div>
  );
}
