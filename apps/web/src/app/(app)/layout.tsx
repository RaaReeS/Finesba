import { cookies } from "next/headers";
import { Suspense } from "react";

import { AppSidebar } from "@/components/app/app-sidebar";
import { AppTopbar } from "@/components/app/app-topbar";
import { DemoBanner } from "@/components/demo/demo-banner";
import { NoticeToast } from "@/components/app/notice-toast";
import { ThemeSync } from "@/components/app/theme-sync";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { getMe } from "@/lib/api/me";

/**
 * Shell del área privada: menú lateral plegable (Ctrl+B, recuerda su estado en
 * una cookie), barra superior y contenido. El proxy ya ha comprobado la sesión.
 */
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <Suspense fallback={<AppShellSkeleton />}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}

async function AppShell({ children }: { children: React.ReactNode }) {
  const [cookieStore, me] = await Promise.all([cookies(), getMe()]);
  const defaultOpen = cookieStore.get("sidebar_state")?.value !== "false";
  const organization = me.organizations.find((o) => o.id === me.profile.default_organization_id);

  return (
    <SidebarProvider defaultOpen={defaultOpen}>
      <AppSidebar
        user={{ name: me.profile.full_name ?? me.email ?? "Usuario", email: me.email ?? "" }}
        organizationName={organization?.name ?? null}
      />
      <SidebarInset id="contenido">
        <AppTopbar />
        {organization?.is_demo ? <DemoBanner expiresAt={organization.demo_expires_at} /> : null}
        {/* Las pantallas que lo necesitan (revisión: documento + formulario) usan más ancho. */}
        <div className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 has-[[data-layout=wide]]:max-w-[1600px] sm:px-6">
          {children}
        </div>
      </SidebarInset>
      <ThemeSync theme={me.settings.theme} />
      <Suspense>
        <NoticeToast />
      </Suspense>
    </SidebarProvider>
  );
}

function AppShellSkeleton() {
  return (
    <div className="flex min-h-svh" aria-busy="true">
      <span className="sr-only">Cargando…</span>
      <div className="hidden w-64 shrink-0 border-r bg-sidebar p-3 md:block">
        <div className="h-8 w-28 animate-pulse rounded bg-muted" />
        <div className="mt-6 grid gap-2">
          {Array.from({ length: 6 }, (_, i) => (
            <div key={i} className="h-7 animate-pulse rounded bg-muted" />
          ))}
        </div>
      </div>
      <div className="flex-1">
        <div className="h-14 border-b" />
        <div className="mx-auto max-w-6xl px-6 py-8">
          <div className="h-8 w-56 animate-pulse rounded bg-muted" />
        </div>
      </div>
    </div>
  );
}
