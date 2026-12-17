import Link from "next/link";

import { Logo } from "@/components/brand/logo";

const COLUMNS = [
  {
    title: "Producto",
    links: [
      { href: "/#funciones", label: "Funciones" },
      { href: "/#como-funciona", label: "Cómo funciona" },
      { href: "/#preguntas", label: "Preguntas frecuentes" },
    ],
  },
  {
    title: "Cuenta",
    links: [
      { href: "/registro", label: "Crear cuenta" },
      { href: "/iniciar-sesion", label: "Iniciar sesión" },
    ],
  },
  {
    title: "Información",
    links: [
      { href: "/privacidad", label: "Privacidad" },
      { href: "/estado", label: "Estado del servicio" },
    ],
  },
];

export function SiteFooter() {
  return (
    <footer className="border-t">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[1.5fr_repeat(3,1fr)]">
        <div className="grid content-start gap-3">
          <Logo />
          <p className="max-w-xs text-sm text-muted-foreground">
            Extracción, validación y análisis de facturas para autónomos y pequeñas empresas.
          </p>
        </div>
        {COLUMNS.map((column) => (
          <nav key={column.title} aria-label={column.title}>
            <p className="text-sm font-medium">{column.title}</p>
            <ul className="mt-3 grid gap-2 text-sm">
              {column.links.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className="text-muted-foreground hover:text-foreground">
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <div className="border-t">
        <p className="mx-auto max-w-6xl px-4 py-6 text-xs text-muted-foreground sm:px-6">
          © 2026 Finesba · Proyecto en desarrollo. Finesba no emite facturas ni sustituye el
          asesoramiento fiscal profesional.
        </p>
      </div>
    </footer>
  );
}
