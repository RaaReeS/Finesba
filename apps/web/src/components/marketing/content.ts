import {
  Building2,
  Calculator,
  ChartColumn,
  Download,
  FileSearch,
  type LucideIcon,
  ScanText,
  ShieldCheck,
  UserRound,
  Users,
} from "lucide-react";

/**
 * Contenido de la landing en un solo lugar.
 *
 * `status` refleja el estado REAL de cada funcionalidad. Se actualiza al cerrar
 * cada fase: la página nunca presenta como disponible algo que no lo está.
 */
export type FeatureStatus = "available" | "in_progress";

export type Feature = {
  icon: LucideIcon;
  title: string;
  description: string;
  status: FeatureStatus;
};

export const FEATURES: Feature[] = [
  {
    icon: ScanText,
    title: "Extracción automática",
    description:
      "Lee el texto de los PDF digitales y aplica OCR a escaneos y fotos para proponer proveedor, NIF, número, fechas, bases, IVA, retenciones y total. Funciona con reglas en el propio servidor: con formatos poco habituales algunos campos pueden quedar vacíos.",
    status: "available",
  },
  {
    icon: FileSearch,
    title: "Cada dato con su origen",
    description:
      "Junto a cada campo verás el fragmento exacto del documento del que sale. Si un dato no aparece en la factura, se queda vacío: nunca se inventa.",
    status: "available",
  },
  {
    icon: Calculator,
    title: "Comprobaciones fiscales",
    description:
      "Verifica que base, IVA, retenciones y total cuadran, que el NIF o CIF tiene un formato válido y detecta posibles duplicados y cambios de IBAN de un proveedor. Tú decides: nada se confirma sin revisión.",
    status: "available",
  },
  {
    icon: ChartColumn,
    title: "Panel de gastos y asistente",
    description:
      "Gasto mensual, por categoría y por proveedor, IVA soportado, pendientes y vencimientos. Y pregunta en lenguaje natural («¿Qué vence esta semana?»): el asistente responde con tus facturas confirmadas y te enseña de cuáles sale cada cifra.",
    status: "available",
  },
  {
    icon: Download,
    title: "Exportación",
    description:
      "Descarga tus datos en CSV, Excel, JSON o un informe PDF, filtrando por fechas, proveedores y categorías.",
    status: "available",
  },
  {
    icon: ShieldCheck,
    title: "Privacidad por diseño",
    description:
      "Tus datos están aislados en la base de datos, los documentos se guardan en privado y el modo por defecto no envía nada a servicios externos de IA.",
    status: "available",
  },
];

export const STEPS = [
  {
    title: "Sube tus facturas",
    description: "Arrastra varios PDF, JPG o PNG a la vez. Se validan antes de procesarlos.",
  },
  {
    title: "Finesba las lee",
    description: "Extrae el texto, identifica cada campo y guarda de dónde lo ha sacado.",
  },
  {
    title: "Revisas y confirmas",
    description:
      "Documento y datos lado a lado. Las posibles incidencias aparecen señaladas para que decidas tú.",
  },
  {
    title: "Analizas tus gastos",
    description: "Las facturas confirmadas alimentan el panel, los informes y las exportaciones.",
  },
] as const;

export const AUDIENCES: { icon: LucideIcon; title: string; points: string[] }[] = [
  {
    icon: UserRound,
    title: "Autónomos",
    points: [
      "Deja de teclear cada factura de gasto.",
      "Ten a mano el IVA soportado que has registrado.",
      "Recibe avisos antes de que una factura venza.",
    ],
  },
  {
    icon: Building2,
    title: "Pequeñas empresas",
    points: [
      "Un único lugar para las facturas de todos tus proveedores.",
      "Detecta facturas duplicadas antes de pagarlas dos veces.",
      "Compara el gasto por proveedor y por periodo.",
    ],
  },
  {
    icon: Users,
    title: "Departamentos administrativos",
    points: [
      "Revisión rápida con el documento original siempre visible.",
      "Historial de cambios de cada factura.",
      "Exportaciones limpias para contabilidad o tu gestoría.",
    ],
  },
];

export const FAQ = [
  {
    q: "¿Qué documentos puedo subir?",
    a: "Facturas en PDF, JPG o PNG de hasta 15 MB (los PDF, de hasta 50 páginas). De los PDF digitales se lee el texto directamente; a los escaneos y fotos se les aplica OCR (hasta 10 páginas por documento). Una foto nítida y recta da mejores resultados.",
  },
  {
    q: "¿Tengo que contratar un servicio de inteligencia artificial?",
    a: "No. El modo por defecto funciona con OCR y reglas que se ejecutan en el propio servidor de Finesba, sin coste adicional. Más adelante podrás activar un proveedor de IA externo de forma opcional; antes de enviarle ningún documento se te pedirá consentimiento explícito.",
  },
  {
    q: "¿Los datos extraídos son siempre correctos?",
    a: "No siempre, y por eso la revisión humana forma parte del proceso. Cada dato muestra el fragmento del documento que lo respalda, los campos dudosos aparecen señalados y los cálculos (sumas, IVA, retenciones) se comprueban con código, no con IA.",
  },
  {
    q: "¿Quién puede ver mis facturas?",
    a: "Solo tú y las personas de tu espacio de trabajo. El aislamiento se aplica en el servidor y en la propia base de datos, y los documentos se guardan en un almacenamiento privado al que solo se accede con enlaces temporales.",
  },
  {
    q: "¿Finesba emite facturas o sustituye a mi gestoría?",
    a: "No. Finesba organiza y analiza las facturas que recibes. No emite facturas, no presenta impuestos y no sustituye el asesoramiento fiscal profesional.",
  },
  {
    q: "¿Cuánto cuesta?",
    a: "Finesba está en desarrollo y su uso actual es gratuito. No se pide tarjeta para registrarse.",
  },
  {
    q: "¿Puedo borrar mis datos?",
    a: "Sí. Desde «Mi cuenta» puedes eliminar tu cuenta en cualquier momento; se borran tu perfil y todos los datos de tus espacios de trabajo no compartidos.",
  },
] as const;

export const NAV_LINKS = [
  { href: "/#funciones", label: "Funciones" },
  { href: "/#como-funciona", label: "Cómo funciona" },
  { href: "/#para-quien", label: "Para quién" },
  { href: "/#preguntas", label: "Preguntas" },
] as const;
