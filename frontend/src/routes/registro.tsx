import { Suspense } from "react";
import {
  Heading,
  Separator,
  Stack,
  Text,
} from "@chakra-ui/react";
import { AuthCard, AuthPage } from "@/components/auth/auth_card";

import RegistrationForm from "@/components/auth/RegistrationForm";

function RegistrationFormPlaceholder() {
  return (
    <AuthCard>
      <Stack gap={6} align="center">
        <Heading as="h1" fontSize="2xl">
          Crear cuenta
        </Heading>
        <Text color="fg.muted" textAlign="center">
          Registrate para ver tus pedidos, presupuestos y entregas.
        </Text>
        <Separator />
      </Stack>
    </AuthCard>
  );
}


function RegistroPage() {
  return (
    <AuthPage>
      <Suspense fallback={<RegistrationFormPlaceholder />}>
          <RegistrationForm />
        </Suspense>
    </AuthPage>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";
import { authFromSearchSchema } from "@/router/searchSchemas";

export const Route = createFileRoute("/registro")({
  head: () => ({ meta: [{ title: "Crear cuenta · Pastelería Toscana" }] }),
  validateSearch: authFromSearchSchema,
  errorComponent: RouteErrorFallback,
  component: RegistroPage,
});
