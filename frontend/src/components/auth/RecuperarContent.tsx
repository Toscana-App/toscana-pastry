"use client";

import { useSearchParams } from "@/router/navigation";

import PasswordRecoveryForm from "@/components/auth/PasswordRecoveryForm";
import PasswordResetForm from "@/components/auth/PasswordResetForm";

/**
 * Contenido de /recuperar: con ?token= se muestra el form de nueva
 * contraseña; sin token, el form de solicitud de enlace por email.
 */
export default function RecuperarContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");

  return token ? <PasswordResetForm token={token} /> : <PasswordRecoveryForm />;
}
