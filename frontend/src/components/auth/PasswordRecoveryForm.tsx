"use client";

import { useCallback, useId, useState, type FormEvent } from "react";
import {
  Alert,
  Box,
  Button,
  Field,
  Heading,
  Input,
  Link,
  Stack,
  Text,
} from "@chakra-ui/react";
import { gooeyToast } from "goey-toast";
import { authService } from "@/services/authService";

/**
 * Solicitud de recuperación de contraseña (flujo de email).
 * Respuesta genérica (202) sin importar si el email existe: la
 * anti-enumeración del servidor se respeta en el cliente mostrando siempre
 * el mismo estado de éxito.
 */
export default function PasswordRecoveryForm() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const emailId = useId();

  const handleSubmit = useCallback(
    (event: FormEvent) => {
      event.preventDefault();
      const trimmedEmail = email.trim().toLowerCase();
      if (!trimmedEmail || submitting) return;
      setSubmitting(true);
      setError(null);
      authService
        .requestPasswordRecovery(trimmedEmail)
        .then(() => {
          gooeyToast.success("Si la cuenta existe, enviámos el enlace.");
          setSent(true);
        })
        .catch(() => {
          setError(
            "No pudimos procesar la solicitud. Intentá de nuevo.",
          );
        })
        .finally(() => setSubmitting(false));
    },
    [email, submitting],
  );

  if (sent) {
    return (
      <Box
        width="full"
        maxW="400px"
        p={8}
        borderRadius="lg"
        borderWidth="1px"
        borderColor="border"
        boxShadow="lg"
        bg="bg.panel"
        data-testid="recovery-sent"
      >
        <Stack gap={6} align="center">
          <Heading as="h1" fontSize="2xl" textAlign="center">
            Verificá tu email
          </Heading>
          <Text color="fg.muted" textAlign="center" fontSize="sm">
            Si existe una cuenta con ese email, te enviámos un enlace para
            restablecer la contraseña.
          </Text>
          <Text fontSize="sm" textAlign="center">
            ¿No llegó? Revisá la carpeta de spam.{" "}
            <Link asChild fontSize="sm">
              <a href="/login">Volver a entrar</a>
            </Link>
          </Text>
        </Stack>
      </Box>
    );
  }

  return (
    <Box
      width="full"
      maxW="400px"
      p={8}
      borderRadius="lg"
      borderWidth="1px"
      borderColor="border"
      boxShadow="lg"
      bg="bg.panel"
    >
      <form onSubmit={handleSubmit} noValidate>
        <Stack gap={6} width="full">
          <Heading as="h1" fontSize="2xl" textAlign="center">
            Recuperar contraseña
          </Heading>
          <Text color="fg.muted" textAlign="center" fontSize="sm">
            Ingresá el email de tu cuenta y te enviámos un enlace para
            restablecerla.
          </Text>

          {error && (
            <Alert.Root status="error">
              <Alert.Content>
                <Alert.Description fontSize="sm">{error}</Alert.Description>
              </Alert.Content>
            </Alert.Root>
          )}

          <Field.Root>
            <Field.Label htmlFor={emailId} fontSize="sm">
              Email
            </Field.Label>
            <Input
              id={emailId}
              data-testid="recovery-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="tu@email.com"
            />
          </Field.Root>

          <Button
            type="submit"
            size="lg"
            width="full"
            loading={submitting}
            disabled={!email.trim()}
          >
            Enviar enlace de recuperación
          </Button>

          <Text fontSize="sm" color="fg.muted" textAlign="center">
            ¿No tenés una cuenta?{" "}
            <Link asChild fontSize="sm">
              <a href="/registro">Registrate</a>
            </Link>
          </Text>
        </Stack>
      </form>
    </Box>
  );
}
