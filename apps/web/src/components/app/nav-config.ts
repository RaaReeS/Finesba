import {
  Building2,
  Download,
  FileText,
  LayoutDashboard,
  MessageCircleQuestion,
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
    items: [
      { title: "Panel", href: "/panel", icon: LayoutDashboard, available: true },
      { title: "Asistente", href: "/asistente", icon: MessageCircleQuestion, available: true },
    ],
  },
  {
    label: "Facturas",
    items: [
      { title: "Facturas", href: "/facturas", icon: FileText, available: true },
      { title: "Subir facturas", href: "/facturas/subir", icon: Upload, available: true },
      { title: "Proveedores", href: "/proveedores", icon: Building2, available: true },
      { title: "Categorías", href: "/categorias", icon: Tags, available: true },
      { title: "Exportar", href: "/exportar", icon: Download, available: true },
    ],
  },
  {
    label: "Cuenta",
    items: [{ title: "Mi cuenta", href: "/cuenta", icon: Settings, available: true }],
  },
];

/**
 * Entrada activa del menú: la más específica que coincide con la ruta
 * («/facturas/subir» activa «Subir facturas», no también «Facturas»).
 */
export function activeHref(pathname: string): string | undefined {
  return NAV_GROUPS.flatMap((g) => g.items)
    .filter((i) => i.available && (pathname === i.href || pathname.startsWith(`${i.href}/`)))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href;
}

/** Título de cada ruta para la barra superior (migas de pan). */
export function titleForPath(pathname: string): string {
  if (/^\/facturas\/[^/]+\/revisar$/.test(pathname)) return "Revisar factura";
  if (/^\/proveedores\/[^/]+$/.test(pathname)) return "Proveedor";
  const all = NAV_GROUPS.flatMap((g) => g.items).sort((a, b) => b.href.length - a.href.length);
  return all.find((i) => pathname === i.href || pathname.startsWith(`${i.href}/`))?.title ?? "";
}
