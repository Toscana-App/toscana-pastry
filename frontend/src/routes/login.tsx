import { Suspense } from "react";
import {
  Button,
  Heading,
  Separator,
  Stack,
  Text,
} from "@chakra-ui/react";
import { AuthCard, AuthPage } from "@/components/auth/auth_card";

import LoginForm from "@/components/auth/LoginForm";
import { GoogleIcon } from "@/components/ui/google-icon";

function LoginFormPlaceholder() {
  return (
    <AuthCard>
      <Stack gap={6} align="center">
        <Heading as="h1" fontSize="2xl">Iniciar sesión</Heading>
        <Text color="fg.muted" textAlign="center">
          Continuá con tu cuenta de Google
        </Text>
        <Separator width="full" />
        <Button variant="outline" size="lg" width="full" disabled>
          <GoogleIcon />
          Continuar con Google
        </Button>
      </Stack>
    </AuthCard>
  );
}


function LoginPage() {
  const googleClientId = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "";
  return (
    <>
      {}
<script async src="https://accounts.google.com/gsi/client" />
      <AuthPage>
        <Suspense fallback={<LoginFormPlaceholder />}>
            <LoginForm googleClientId={googleClientId || undefined} />
          </Suspense>
      </AuthPage>
    </>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { authFromSearchSchema } from "@/router/searchSchemas";

export const Route = createFileRoute("/login")({
  validateSearch: authFromSearchSchema,
  errorComponent: RouteErrorFallback,
  component: LoginPage,
});
