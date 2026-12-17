import Link from "next/link";
import { Suspense } from "react";

import { Logo } from "@/components/brand/logo";
import { NoticeToast } from "@/components/app/notice-toast";
import { UserMenu } from "@/components/app/user-menu";
import { ThemeToggle } from "@/components/theme-toggle";
import { getMe } from "@/lib/api/me";

/**
 * Layout del área privada. El proxy ya ha comprobado la sesión; aquí se
 * cargan los datos del usuario desde el API. La navegación lateral completa
 * llega en la Fase 3.
 */
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-20 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
          <Link href="/panel" aria-label="Finesba, ir al panel" className="rounded-md">
            <Logo />
          </Link>
          <div className="flex items-center gap-1">
            <ThemeToggle />
            <Suspense fallback={<div className="size-8 animate-pulse rounded-full bg-muted" />}>
              <CurrentUserMenu />
            </Suspense>
          </div>
        </div>
      </header>
      <main id="contenido" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
        {children}
      </main>
      <Suspense>
        <NoticeToast />
      </Suspense>
    </div>
  );
}

async function CurrentUserMenu() {
  const me = await getMe();
  return <UserMenu name={me.profile.full_name ?? me.email ?? "Usuario"} email={me.email ?? ""} />;
}
