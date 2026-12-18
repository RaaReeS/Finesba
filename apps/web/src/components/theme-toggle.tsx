"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";

import { updateThemeAction } from "@/app/(app)/actions";
import { Button } from "@/components/ui/button";

/**
 * Alterna claro/oscuro. Con `persist`, la elección se guarda también en la cuenta
 * del usuario para restaurarla en otros navegadores.
 */
export function ThemeToggle({ persist = false }: { persist?: boolean }) {
  const { resolvedTheme, setTheme } = useTheme();
  const isDark = resolvedTheme === "dark";

  function toggle() {
    const next = isDark ? "light" : "dark";
    setTheme(next);
    if (persist) void updateThemeAction(next);
  }

  return (
    <Button
      variant="ghost"
      size="icon"
      onClick={toggle}
      // Etiqueta fija: en el servidor no se conoce el tema guardado en el navegador, y
      // una etiqueta que dependiera de él no coincidiría al hidratar.
      aria-label="Cambiar entre modo claro y oscuro"
      title="Cambiar entre modo claro y oscuro"
    >
      {/* Por lo mismo, se renderizan ambos iconos y CSS decide cuál se ve */}
      <Sun className="hidden size-4 dark:block" aria-hidden="true" />
      <Moon className="size-4 dark:hidden" aria-hidden="true" />
    </Button>
  );
}
