"use client";

import { Menu } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { NAV_LINKS } from "@/components/marketing/content";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

export function MobileNav() {
  const [open, setOpen] = useState(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="ghost" size="icon" className="md:hidden" aria-label="Abrir menú">
          <Menu className="size-5" aria-hidden="true" />
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="w-72">
        <SheetHeader>
          <SheetTitle>Menú</SheetTitle>
        </SheetHeader>
        <nav aria-label="Principal (móvil)" className="grid gap-1 px-4">
          {NAV_LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              onClick={() => setOpen(false)}
              className="rounded-md px-3 py-2.5 text-sm hover:bg-muted"
            >
              {link.label}
            </Link>
          ))}
          <div className="mt-4 grid gap-2 border-t pt-4">
            <Button asChild variant="outline">
              <Link href="/iniciar-sesion">Iniciar sesión</Link>
            </Button>
            <Button asChild>
              <Link href="/registro">Crear cuenta</Link>
            </Button>
          </div>
        </nav>
      </SheetContent>
    </Sheet>
  );
}
