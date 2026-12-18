import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AuthCard, AuthFormSkeleton } from "@/components/auth/auth-card";
import { DemoButton } from "@/components/demo/demo-button";

import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Iniciar sesión" };

const NOTICES: Record<string, string> = {
  "enlace-invalido": "El enlace no es válido o ha caducado. Solicita uno nuevo.",
};

export default function LoginPage({ searchParams }: PageProps<"/iniciar-sesion">) {
  return (
    <>
      <AuthCard
        title="Inicia sesión"
        description="Accede a tus facturas y a tu panel."
        footer={
          <>
            ¿No tienes cuenta?{" "}
            <Link
              href="/registro"
              className="font-medium text-foreground underline-offset-4 hover:underline"
            >
              Regístrate
            </Link>
          </>
        }
      >
        <Suspense fallback={<AuthFormSkeleton />}>
          {searchParams.then(({ next, error }) => (
            <LoginForm
              next={typeof next === "string" ? next : undefined}
              notice={typeof error === "string" ? NOTICES[error] : undefined}
            />
          ))}
        </Suspense>
      </AuthCard>
      <div className="mt-4 flex flex-col items-center gap-1 text-sm text-muted-foreground">
        <span>¿Solo quieres echar un vistazo?</span>
        <DemoButton variant="outline" size="sm" label="Probar la demo con datos ficticios" />
      </div>
    </>
  );
}
