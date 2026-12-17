"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

const INTERVAL_MS = 3000;
// Tope de seguridad: si algo se queda atascado, deja de consultar tras 10 minutos.
const MAX_MS = 10 * 60 * 1000;

/**
 * Vuelve a pedir los datos del servidor cada pocos segundos mientras haya
 * documentos en cola o procesándose. Solo con la pestaña visible.
 */
export function AutoRefresh({ active }: { active: boolean }) {
  const router = useRouter();

  useEffect(() => {
    if (!active) return;
    const started = Date.now();
    const timer = window.setInterval(() => {
      if (Date.now() - started > MAX_MS) {
        window.clearInterval(timer);
        return;
      }
      if (document.visibilityState === "visible") router.refresh();
    }, INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [active, router]);

  return null;
}
