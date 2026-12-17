"use client";

import { useTheme } from "next-themes";
import { useEffect, useRef } from "react";

/**
 * Aplica una vez, al entrar en la aplicación, el tema guardado en la cuenta.
 * Así la preferencia se conserva entre navegadores y dispositivos.
 */
export function ThemeSync({ theme }: { theme: "system" | "light" | "dark" }) {
  const { theme: current, setTheme } = useTheme();
  const applied = useRef(false);
  useEffect(() => {
    if (applied.current) return;
    applied.current = true;
    if (current !== theme) setTheme(theme);
  }, [current, setTheme, theme]);
  return null;
}
