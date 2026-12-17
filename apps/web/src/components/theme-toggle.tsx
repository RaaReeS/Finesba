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
      aria-label={isDark ? "Activar modo claro" : "Activar modo oscuro"}
    >
      {/* Ambos iconos se renderizan; CSS decide cuál se ve para evitar desajustes de hidratación */}
      <Sun className="hidden size-4 dark:block" aria-hidden="true" />
      <Moon className="size-4 dark:hidden" aria-hidden="true" />
    </Button>
  );
}
