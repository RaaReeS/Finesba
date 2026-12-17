"use client";

import { usePathname } from "next/navigation";

import { titleForPath } from "@/components/app/nav-config";
import { ThemeToggle } from "@/components/theme-toggle";
import { SidebarTrigger } from "@/components/ui/sidebar";

export function AppTopbar() {
  const pathname = usePathname();
  const title = titleForPath(pathname);
  return (
    <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-2 border-b bg-background/95 px-4 backdrop-blur">
      <SidebarTrigger className="-ml-1" aria-label="Mostrar u ocultar el menú lateral (Ctrl+B)" />
      <span aria-hidden="true" className="mr-1 h-4 w-px bg-border" />
      <p className="truncate text-sm font-medium">{title}</p>
      <div className="ml-auto">
        <ThemeToggle persist />
      </div>
    </header>
  );
}
