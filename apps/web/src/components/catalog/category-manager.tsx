"use client";

import { Check, LoaderCircle, Pencil, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useId, useState, useTransition } from "react";
import { toast } from "sonner";

import {
  createCategoryAction,
  deleteCategoryAction,
  updateCategoryAction,
} from "@/app/(app)/categorias/actions";
import { CategoryDot } from "@/components/invoices/payment-badge";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { Category } from "@/lib/api/invoices";
import { cn } from "@/lib/utils";

// Paleta con contraste suficiente sobre fondo claro y oscuro (solo para el punto de color).
const PALETTE = [
  "#2f5bea",
  "#0ea5e9",
  "#16a34a",
  "#ca8a04",
  "#ea580c",
  "#dc2626",
  "#db2777",
  "#9333ea",
  "#64748b",
];

function usage(c: Category) {
  const parts = [];
  parts.push(c.invoice_count === 1 ? "1 factura" : `${c.invoice_count} facturas`);
  if (c.supplier_count > 0) {
    parts.push(c.supplier_count === 1 ? "1 proveedor" : `${c.supplier_count} proveedores`);
  }
  return parts.join(" · ");
}

export function CategoryManager({
  categories,
  canWrite,
}: {
  categories: Category[];
  canWrite: boolean;
}) {
  const own = categories.filter((c) => !c.is_system);
  const system = categories.filter((c) => c.is_system);
  return (
    <div className="grid gap-8">
      <section aria-labelledby="titulo-propias" className="grid gap-3">
        <div>
          <h2 id="titulo-propias" className="text-lg font-semibold tracking-tight">
            Tus categorías
          </h2>
          <p className="text-sm text-muted-foreground">
            Créalas a tu medida. Al borrar una, sus facturas quedan sin categoría.
          </p>
        </div>
        {canWrite ? <CategoryEditor mode="create" /> : null}
        {own.length === 0 ? (
          <p className="rounded-xl border border-dashed px-4 py-6 text-center text-sm text-muted-foreground">
            Aún no has creado ninguna categoría propia.
          </p>
        ) : (
          <ul className="divide-y rounded-xl border bg-card">
            {own.map((c) => (
              <CategoryRow key={c.id} category={c} canWrite={canWrite} />
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="titulo-comunes" className="grid gap-3">
        <div>
          <h2 id="titulo-comunes" className="text-lg font-semibold tracking-tight">
            Categorías comunes
          </h2>
          <p className="text-sm text-muted-foreground">
            Disponibles en todas las cuentas. No se pueden cambiar.
          </p>
        </div>
        <ul className="divide-y rounded-xl border bg-card">
          {system.map((c) => (
            <CategoryRow key={c.id} category={c} canWrite={false} />
          ))}
        </ul>
      </section>
    </div>
  );
}

function CategoryRow({ category, canWrite }: { category: Category; canWrite: boolean }) {
  const [pending, startTransition] = useTransition();
  return (
    <li className="flex flex-wrap items-center gap-3 px-4 py-3">
      <CategoryDot color={category.color} />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{category.name}</p>
        <p className="text-xs text-muted-foreground">
          {category.invoice_count > 0 ? (
            <Link
              href={`/facturas?categoria=${category.id}`}
              className="underline-offset-2 hover:underline"
            >
              {usage(category)}
            </Link>
          ) : (
            usage(category)
          )}
        </p>
      </div>
      {canWrite ? (
        <div className="flex items-center gap-1">
          <CategoryEditor mode="edit" category={category} />
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="size-8 text-muted-foreground hover:text-destructive"
                aria-label={`Eliminar la categoría ${category.name}`}
                disabled={pending}
              >
                <Trash2 aria-hidden="true" />
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>¿Eliminar «{category.name}»?</AlertDialogTitle>
                <AlertDialogDescription>
                  {category.invoice_count + category.supplier_count > 0
                    ? `Se usa en ${usage(category)}: quedarán sin categoría. `
                    : ""}
                  No se borra ninguna factura.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancelar</AlertDialogCancel>
                <AlertDialogAction
                  onClick={() =>
                    startTransition(async () => {
                      const result = await deleteCategoryAction(category.id);
                      if (result.ok) toast.success("Categoría eliminada.");
                      else toast.error(result.message);
                    })
                  }
                >
                  Eliminar
                </AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      ) : null}
    </li>
  );
}

function CategoryEditor(
  props: { mode: "create"; category?: undefined } | { mode: "edit"; category: Category },
) {
  const { mode, category } = props;
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(category?.name ?? "");
  const [color, setColor] = useState<string | null>(category?.color ?? PALETTE[0] ?? null);
  const [error, setError] = useState<string>();
  const [pending, startTransition] = useTransition();
  const id = useId();

  function submit(event: React.FormEvent) {
    event.preventDefault();
    startTransition(async () => {
      const result =
        mode === "create"
          ? await createCategoryAction(name, color)
          : await updateCategoryAction(category.id, name, color);
      if (result.ok) {
        toast.success(mode === "create" ? "Categoría creada." : "Categoría guardada.");
        setError(undefined);
        setOpen(false);
        if (mode === "create") setName("");
      } else {
        setError(result.fieldErrors?.name ?? result.message);
      }
    });
  }

  const form = (
    <form
      onSubmit={submit}
      className="grid gap-3"
      aria-label={mode === "create" ? "Nueva categoría" : `Editar ${category?.name}`}
    >
      <div className="grid gap-1.5">
        <Label htmlFor={`${id}-nombre`}>{mode === "create" ? "Nueva categoría" : "Nombre"}</Label>
        <Input
          id={`${id}-nombre`}
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={60}
          required
          autoComplete="off"
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${id}-error` : undefined}
          placeholder={mode === "create" ? "Por ejemplo: Formación" : undefined}
        />
        {error ? (
          <p id={`${id}-error`} className="text-xs text-destructive">
            {error}
          </p>
        ) : null}
      </div>
      <fieldset className="grid gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">Color</legend>
        <div className="flex flex-wrap gap-1.5">
          {PALETTE.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => setColor(c)}
              aria-pressed={color === c}
              aria-label={`Color ${c}`}
              className={cn(
                "grid size-7 place-items-center rounded-full ring-offset-2 ring-offset-background focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none",
                color === c && "ring-2 ring-foreground",
              )}
              style={{ backgroundColor: c }}
            >
              {color === c ? <Check className="size-4 text-white" aria-hidden="true" /> : null}
            </button>
          ))}
        </div>
      </fieldset>
      <Button type="submit" disabled={pending || !name.trim()} className="justify-self-start">
        {pending ? <LoaderCircle className="animate-spin" aria-hidden="true" /> : null}
        {mode === "create" ? (
          <>
            <Plus aria-hidden="true" />
            Crear categoría
          </>
        ) : (
          "Guardar"
        )}
      </Button>
    </form>
  );

  if (mode === "create") {
    return <div className="rounded-xl border bg-card p-4">{form}</div>;
  }
  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        if (next) {
          setName(category.name);
          setColor(category.color);
          setError(undefined);
        }
        setOpen(next);
      }}
    >
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="size-8 text-muted-foreground"
          aria-label={`Editar la categoría ${category.name}`}
        >
          <Pencil aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80">
        {form}
      </PopoverContent>
    </Popover>
  );
}
