import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Suspense } from "react";

import { PageHeader } from "@/components/app/page-header";
import { Separator } from "@/components/ui/separator";
import { getAiSettings } from "@/lib/api/ai";
import { getMe } from "@/lib/api/me";

import {
  ChangePasswordForm,
  DeleteAccountDialog,
  ProfileForm,
  ThemePreference,
} from "./account-forms";
import { AiProviderForm } from "./ai-provider-form";

export const metadata: Metadata = { title: "Mi cuenta" };

export default function AccountPage() {
  return (
    <div className="grid max-w-3xl gap-8">
      <PageHeader title="Mi cuenta" description="Gestiona tu perfil, preferencias y seguridad." />
      <Suspense fallback={<AccountSkeleton />}>
        <AccountSections />
      </Suspense>
    </div>
  );
}

async function AccountSections() {
  const [me, ai] = await Promise.all([getMe(), getAiSettings()]);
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
      <Section
        title="Lectura de facturas y asistente"
        description="Con qué se extraen los datos de las facturas que subes (siempre las revisas tú antes de confirmarlas) y se interpretan las preguntas al asistente."
      >
        {ai.demo ? (
          <p className="rounded-lg border p-3 text-sm text-muted-foreground">
            En la demostración las facturas se leen solo con reglas, en este servidor: no se envía
            nada a servicios de IA externos. En una cuenta normal puedes elegir Ollama, OpenAI o
            Gemini con tu consentimiento.
          </p>
        ) : (
          <AiProviderForm
            current={ai.provider}
            consentAt={ai.consent_at}
            providers={ai.providers}
            usage={ai.usage}
          />
        )}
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
