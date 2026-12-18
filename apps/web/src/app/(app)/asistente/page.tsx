import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/app/page-header";
import { AssistantChat } from "@/components/assistant/assistant-chat";

export const metadata: Metadata = { title: "Asistente" };

export default function AssistantPage() {
  return (
    <div className="mx-auto grid w-full max-w-3xl grid-cols-1 gap-6">
      <PageHeader
        title="Asistente"
        description="Pregunta por tus gastos, pagos pendientes, vencimientos, proveedores o IVA. Cada respuesta enseña las facturas de las que sale."
      />
      <AssistantChat />
      <p className="text-xs text-muted-foreground">
        Las cifras las calcula Finesba con consultas fijas sobre tus facturas confirmadas: el
        asistente no inventa datos ni puede modificar nada. Las preguntas se interpretan con reglas;
        si en{" "}
        <Link href="/cuenta" className="underline">
          Mi cuenta
        </Link>{" "}
        elegiste un modelo de IA, solo se le envía el texto de las preguntas que las reglas no
        entienden. La conversación no se guarda.
      </p>
    </div>
  );
}
