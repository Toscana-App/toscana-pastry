"use client";

import {
  useCallback,
  useId,
  useMemo,
  useState,
  type FormEvent,
} from "react";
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
import { ApiError } from "@/lib/api";
import { MIN_CLIENT_SCORE, checkPasswordStrength } from "@/lib/zxcvbn";
import PasswordStrengthMeter from "@/components/auth/PasswordStrengthMeter";
import { authService } from "@/services/authService";

const PASSWORD_MAX = 72;

/**
 * Restablecimiento de contraseña (token del link de recuperación).
 * Mismo doble-ingreso + meter de fortaleza que el registro: la contraseña
 * nueva se valida igual antes de enviar.
 */
export default function PasswordResetForm({ token }: { token: string }) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const passwordId = useId();
  const confirmId = useId();

  const strength = useMemo(
    () => (password.length > 0 ? checkPasswordStrength(password) : null),
    [password],
  );

  const mismatch =
    password.length > 0 && confirm.length > 0 && password !== confirm;

  const scoreOk = strength !== null && strength.score >= MIN_CLIENT_SCORE;
  const lengthOk = password.length >= 8 && password.length <= PASSWORD_MAX;
  const canSubmit =
    !submitting && lengthOk && scoreOk && confirm.length > 0 && !mismatch;

  const handleSubmit = useCallback(
    (event: FormEvent) => {
      event.preventDefault();
      if (!canSubmit) return;
      setSubmitting(true);
      setError(null);
      authService
        .resetPassword(token, password)
        .then(() => {
          gooeyToast.success("Contraseña actualizada.");
          setDone(true);
        })
        .catch((err: unknown) => {
          const detail =
            err instanceof ApiError
              ? (err.payload as { detail?: unknown } | null | undefined)
                  ?.detail
              : undefined;
          if (
            err instanceof ApiError &&
            err.status === 400 &&
            detail !== null &&
            typeof detail === "object" &&
            (detail as { code?: unknown }).code === "invalid_token"
          ) {
            setError(
              "El enlace es inválido o ya expiró. Solicitá uno nuevo.",
            );
            return;
          }
          if (err instanceof ApiError) {
            if (typeof detail === "string") {
              setError(detail);
              return;
            }
            if (detail && typeof detail === "object" && "message" in detail) {
              setError(
                (detail as { message?: string }).message ??
                  "Revisá la contraseña e intentá de nuevo.",
              );
              return;
            }
          }
          setError("Algo salió mal. Intentá de nuevo.");
        })
        .finally(() => setSubmitting(false));
    },
    [canSubmit, token, password],
  );

  if (done) {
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
        data-testid="reset-done"
      >
        <Stack gap={6} align="center">
          <Heading as="h1" fontSize="2xl" textAlign="center">
            Contraseña actualizada
          </Heading>
          <Text color="fg.muted" textAlign="center" fontSize="sm">
            Entrá con tu nueva contraseña para continuar.
          </Text>
          <Link asChild>
            <a href="/login">Ir a iniciar sesión</a>
          </Link>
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
            Nueva contraseña
          </Heading>
          <Text color="fg.muted" textAlign="center" fontSize="sm">
            Ingresá tu nueva contraseña dos veces para confirmarla.
          </Text>

          {error && (
            <Alert.Root status="error" data-testid="reset-error">
              <Alert.Content>
                <Alert.Description fontSize="sm">{error}</Alert.Description>
              </Alert.Content>
            </Alert.Root>
          )}

          <Field.Root>
            <Field.Label htmlFor={passwordId} fontSize="sm">
              Nueva contraseña
            </Field.Label>
            <Input
              id={passwordId}
              data-testid="reset-password"
              type="password"
              autoComplete="new-password"
              value={password}
              maxLength={PASSWORD_MAX}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Al menos 8 caracteres"
            />
            <PasswordStrengthMeter value={password} />
          </Field.Root>

          <Field.Root invalid={mismatch}>
            <Field.Label htmlFor={confirmId} fontSize="sm">
              Repetir nueva contraseña
            </Field.Label>
            <Input
              id={confirmId}
              data-testid="reset-confirm"
              type="password"
              autoComplete="new-password"
              value={confirm}
              maxLength={PASSWORD_MAX}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="La misma contraseña, otra vez"
            />
            <Field.ErrorText>
              {mismatch ? "Las contraseñas no coinciden" : undefined}
            </Field.ErrorText>
          </Field.Root>

          <Button
            type="submit"
            size="lg"
            width="full"
            loading={submitting}
            disabled={!canSubmit}
          >
            Actualizar contraseña
          </Button>

          <Text fontSize="sm" color="fg.muted" textAlign="center">
            <Link asChild fontSize="sm">
              <a href="/recuperar">Solicitar otro enlace</a>
            </Link>
          </Text>
        </Stack>
      </form>
    </Box>
  );
}
