import { Suspense } from "react";
import {
  Heading,
  Stack,
  Text,
} from "@chakra-ui/react";
import { AuthCard, AuthPage } from "@/components/auth/auth_card";

import RecuperarContent from "@/components/auth/RecuperarContent";

function RecuperarPlaceholder() {
  return (
    <AuthCard>
      <Stack gap={6} align="center">
        <Heading as="h1" fontSize="2xl">
          Recuperar contraseña
        </Heading>
        <Text color="fg.muted" textAlign="center">
          Ingresá el email de tu cuenta.
        </Text>
      </Stack>
    </AuthCard>
  );
}


function RecuperarPage() {
  return (
    <AuthPage>
      <Suspense fallback={<RecuperarPlaceholder />}>
          <RecuperarContent />
        </Suspense>
    </AuthPage>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";
import { recoverySearchSchema } from "@/router/searchSchemas";

export const Route = createFileRoute("/recuperar")({
  head: () => ({ meta: [{ title: "Recuperar contraseña · Pastelería Toscana" }] }),
  validateSearch: recoverySearchSchema,
  errorComponent: RouteErrorFallback,
  component: RecuperarPage,
});
