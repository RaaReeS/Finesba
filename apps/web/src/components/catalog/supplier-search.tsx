"use client";

import { LoaderCircle, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { SUPPLIER_SORTS, type SupplierSortValue, supplierHref } from "@/lib/catalog/query";

export function SupplierSearch({ q, orden }: { q: string; orden: SupplierSortValue }) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [query, setQuery] = useState(q);
  const [pushed, setPushed] = useState(q);
  const [received, setReceived] = useState(q);
  if (q !== received) {
    setReceived(q);
    if (q !== pushed) {
      setQuery(q);
      setPushed(q);
    }
  }

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed === pushed) return;
    const timer = window.setTimeout(() => {
      setPushed(trimmed);
      startTransition(() => router.replace(supplierHref(trimmed, orden), { scroll: false }));
    }, 350);
    return () => window.clearTimeout(timer);
  }, [query, pushed, orden, router]);

  return (
    <div className="flex flex-wrap items-center gap-2" aria-busy={pending}>
      <div className="relative min-w-56 flex-1">
        <Search
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Buscar por nombre o NIF"
          aria-label="Buscar proveedores"
          className="pl-8"
          maxLength={100}
        />
      </div>
      <Select
        value={orden}
        onValueChange={(v) =>
          startTransition(() =>
            router.replace(supplierHref(query.trim(), v as SupplierSortValue), { scroll: false }),
          )
        }
      >
        <SelectTrigger className="w-auto min-w-48" aria-label="Ordenar">
          <SelectValue />
        </SelectTrigger>
        <SelectContent align="end">
          {SUPPLIER_SORTS.map((o) => (
            <SelectItem key={o.value} value={o.value}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {pending ? (
        <LoaderCircle
          className="size-4 animate-spin text-muted-foreground"
          aria-label="Actualizando el listado"
        />
      ) : null}
    </div>
  );
}
