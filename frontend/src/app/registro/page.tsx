import { headers } from "next/headers";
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

export const metadata = {
  title: "Crear cuenta · Pastelería Toscana",
};

export default function RegistroPage() {
  headers();
  return (
    <AuthPage>
      <Suspense fallback={<RegistrationFormPlaceholder />}>
          <RegistrationForm />
        </Suspense>
    </AuthPage>
  );
}
