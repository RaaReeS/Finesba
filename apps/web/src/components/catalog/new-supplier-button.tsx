"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { SupplierFormFields } from "@/components/catalog/supplier-form";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";

export function NewSupplierButton({
  categories,
}: {
  categories: { id: string; name: string; color: string | null }[];
}) {
  const [open, setOpen] = useState(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button>
          <Plus aria-hidden="true" />
          Nuevo proveedor
        </Button>
      </SheetTrigger>
      <SheetContent className="w-full overflow-y-auto sm:max-w-lg">
        <SheetHeader>
          <SheetTitle>Nuevo proveedor</SheetTitle>
          <SheetDescription>
            Al confirmar facturas, los proveedores se crean solos. Aquí puedes darlos de alta a
            mano.
          </SheetDescription>
        </SheetHeader>
        <div className="px-4 pb-6">
          {/* key: el formulario empieza vacío cada vez que se abre. */}
          {open ? (
            <SupplierFormFields categories={categories} onSaved={() => setOpen(false)} />
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  );
}
