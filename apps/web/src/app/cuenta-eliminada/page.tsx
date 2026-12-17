import type { Metadata } from "next";
import Link from "next/link";

import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

export const metadata: Metadata = { title: "Cuenta eliminada" };

export default function AccountDeletedPage() {
  return (
    <main className="grid min-h-svh place-items-center px-4">
      <div className="grid max-w-sm gap-4 text-center">
        <Logo className="justify-self-center" />
        <h1 className="text-xl font-semibold">Tu cuenta se ha eliminado</h1>
        <p className="text-sm text-muted-foreground">
          Hemos borrado tu perfil y los datos de tus espacios de trabajo no compartidos.
        </p>
        <Button asChild variant="outline" className="justify-self-center">
          <Link href="/">Volver al inicio</Link>
        </Button>
      </div>
    </main>
  );
}
