import Link from "next/link";

import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="grid min-h-svh place-items-center px-4">
      <div className="grid max-w-sm justify-items-center gap-4 text-center">
        <Logo />
        <p className="font-mono text-sm text-primary">404</p>
        <h1 className="text-xl font-semibold">Esta página no existe</h1>
        <p className="text-sm text-muted-foreground">
          Puede que el enlace sea incorrecto o que la página se haya movido.
        </p>
        <div className="flex gap-2">
          <Button asChild variant="outline">
            <Link href="/">Inicio</Link>
          </Button>
          <Button asChild>
            <Link href="/panel">Ir al panel</Link>
          </Button>
        </div>
      </div>
    </main>
  );
}
