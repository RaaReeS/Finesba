import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { AuthCard, AuthFormSkeleton } from "@/components/auth/auth-card";
import { createSupabaseServerClient } from "@/lib/supabase/server";

import { ResetPasswordForm } from "./reset-form";

export const metadata: Metadata = { title: "Nueva contraseña" };

export default function ResetPasswordPage() {
  return (
    <AuthCard title="Elige una nueva contraseña">
      <Suspense fallback={<AuthFormSkeleton />}>
        <ResetGate />
      </Suspense>
    </AuthCard>
  );
}

/** Solo se puede cambiar la contraseña con la sesión creada por el enlace del correo. */
async function ResetGate() {
  const supabase = await createSupabaseServerClient();
  const { data } = await supabase.auth.getClaims();
  if (!data?.claims) {
    return (
      <p className="text-sm text-muted-foreground" role="alert">
        El enlace no es válido o ha caducado.{" "}
        <Link
          href="/recuperar-contrasena"
          className="font-medium text-foreground underline underline-offset-4"
        >
          Solicita uno nuevo
        </Link>
        .
      </p>
    );
  }
  return <ResetPasswordForm />;
}
