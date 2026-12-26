import Script from "next/script";
import { headers } from "next/headers";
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

export const metadata = {
  other: { "google-client-id": process.env.GOOGLE_CLIENT_ID || undefined },
};

export default function LoginPage() {
  headers();
  const googleClientId = process.env.GOOGLE_CLIENT_ID ?? "";
  return (
    <>
      {}
      <Script
        src="https://accounts.google.com/gsi/client"
        strategy="beforeInteractive"
      />
      <AuthPage>
        <Suspense fallback={<LoginFormPlaceholder />}>
            <LoginForm googleClientId={googleClientId || undefined} />
          </Suspense>
      </AuthPage>
    </>
  );
}
