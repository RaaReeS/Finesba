import {
  Building2,
  Download,
  FileText,
  LayoutDashboard,
  type LucideIcon,
  Settings,
  Tags,
  Upload,
} from "lucide-react";

export type NavItem = {
  title: string;
  href: string;
  icon: LucideIcon;
  /**
   * Las secciones aún no implementadas se muestran deshabilitadas y marcadas
   * como «Pronto»: nunca como enlaces que llevan a pantallas vacías o simuladas.
   * Se habilitan en la fase que las construye.
   */
  available: boolean;
};

export const NAV_GROUPS: { label: string; items: NavItem[] }[] = [
  {
    label: "General",
    items: [{ title: "Panel", href: "/panel", icon: LayoutDashboard, available: true }],
  },
  {
    label: "Facturas",
    items: [
      { title: "Facturas", href: "/facturas", icon: FileText, available: false },
      { title: "Subir facturas", href: "/facturas/subir", icon: Upload, available: true },
      { title: "Proveedores", href: "/proveedores", icon: Building2, available: false },
      { title: "Categorías", href: "/categorias", icon: Tags, available: false },
      { title: "Exportar", href: "/exportar", icon: Download, available: false },
    ],
  },
  {
    label: "Cuenta",
    items: [{ title: "Mi cuenta", href: "/cuenta", icon: Settings, available: true }],
  },
];

/** Título de cada ruta para la barra superior (migas de pan). */
export function titleForPath(pathname: string): string {
  if (/^\/facturas\/[^/]+\/revisar$/.test(pathname)) return "Revisar factura";
  const all = NAV_GROUPS.flatMap((g) => g.items).sort((a, b) => b.href.length - a.href.length);
  return all.find((i) => pathname === i.href || pathname.startsWith(`${i.href}/`))?.title ?? "";
}
