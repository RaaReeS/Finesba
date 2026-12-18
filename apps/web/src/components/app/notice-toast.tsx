"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { toast } from "sonner";

const NOTICES: Record<string, string> = {
  "correo-confirmado": "Correo confirmado. ¡Bienvenido a Finesba!",
  "contrasena-actualizada": "Contraseña actualizada.",
  "proveedor-eliminado": "Proveedor eliminado. Sus facturas se conservan.",
};

/** Muestra un aviso puntual indicado en la URL (`?aviso=`) y lo elimina de la barra de direcciones. */
export function NoticeToast() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const notice = params.get("aviso");

  useEffect(() => {
    if (!notice) return;
    const message = NOTICES[notice];
    if (message) toast.success(message);
    const rest = new URLSearchParams(params);
    rest.delete("aviso");
    router.replace(rest.size ? `${pathname}?${rest}` : pathname, { scroll: false });
  }, [notice, params, pathname, router]);

  return null;
}
