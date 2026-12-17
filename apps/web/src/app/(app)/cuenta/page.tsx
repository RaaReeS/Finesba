import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Suspense } from "react";

import { Separator } from "@/components/ui/separator";
import { getMe } from "@/lib/api/me";

import {
  ChangePasswordForm,
  DeleteAccountDialog,
  ProfileForm,
  ThemePreference,
} from "./account-forms";

export const metadata: Metadata = { title: "Mi cuenta" };

export default function AccountPage() {
  return (
    <div className="grid max-w-3xl gap-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Mi cuenta</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Gestiona tu perfil, preferencias y seguridad.
        </p>
      </div>
      <Suspense fallback={<AccountSkeleton />}>
        <AccountSections />
      </Suspense>
    </div>
  );
}

async function AccountSections() {
  const me = await getMe();
  return (
    <div className="grid gap-8">
      <Section title="Perfil" description={`Correo electrónico: ${me.email ?? "—"}`}>
        <ProfileForm fullName={me.profile.full_name ?? ""} />
      </Section>
      <Separator />
      <Section title="Apariencia" description="Se guarda en tu cuenta.">
        <ThemePreference initial={me.settings.theme} />
      </Section>
      <Separator />
      <Section title="Contraseña" description="Por seguridad, necesitas tu contraseña actual.">
        <ChangePasswordForm />
      </Section>
      <Separator />
      <Section
        title="Eliminar cuenta"
        description="Borra tu cuenta y los datos de tus espacios de trabajo no compartidos."
        danger
      >
        <DeleteAccountDialog />
      </Section>
    </div>
  );
}

function Section({
  title,
  description,
  children,
  danger,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  danger?: boolean;
}) {
  const id = `seccion-${title.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <section aria-labelledby={id} className="grid gap-4 md:grid-cols-[220px_1fr] md:gap-8">
      <div>
        <h2 id={id} className={danger ? "font-medium text-destructive" : "font-medium"}>
          {title}
        </h2>
        {description ? <p className="mt-1 text-sm text-muted-foreground">{description}</p> : null}
      </div>
      <div>{children}</div>
    </section>
  );
}

function AccountSkeleton() {
  return (
    <div className="grid gap-8" aria-busy="true">
      <span className="sr-only">Cargando tu cuenta…</span>
      {[0, 1, 2].map((i) => (
        <div key={i} className="grid gap-3 md:grid-cols-[220px_1fr] md:gap-8">
          <div className="h-5 w-32 animate-pulse rounded bg-muted" />
          <div className="h-24 animate-pulse rounded-md bg-muted" />
        </div>
      ))}
    </div>
  );
}
