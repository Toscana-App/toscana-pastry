"use client";

import {
  useCallback,
  useId,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import { useRouter, useSearchParams } from "next/navigation";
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
import { safeRedirectTarget } from "@/lib/portalRoutes";
import { MIN_CLIENT_SCORE, checkPasswordStrength } from "@/lib/zxcvbn";
import PasswordStrengthMeter from "@/components/auth/PasswordStrengthMeter";
import { authService } from "@/services/authService";

const PASSWORD_MIN = 8;
const PASSWORD_MAX = 72;

type FieldError = "email" | "password" | null;

function describeRegisterError(err: unknown): {
  message: string;
  field: FieldError;
} {
  if (err instanceof ApiError) {
    const payload = err.payload as { detail?: unknown } | null | undefined;
    const detail = payload?.detail;
    if (typeof detail === "string") {
      return { message: detail, field: "password" };
    }
    if (detail && typeof detail === "object") {
      const { message, code } = detail as {
        message?: string;
        code?: string;
      };
      return {
        message:
          message ?? "Revisá el formulario e intentá de nuevo.",
        field: code === "email_already_registered" ? "email" : "password",
      };
    }
  }
  return { message: "Algo salió mal. Intentá de nuevo.", field: null };
}

/**
 * Registro de cuenta (rol customer).
 *
 * - Dos campos de contraseña: el usuario ingresa su contraseña 2 veces y
 *   debe ser idéntica para avanzar (validación de igualdad en vivo).
 * - Meter de fortaleza interactivo (zxcvbn, score >= 3 para habilitar el
 *   submit). Spec: odd/tasks/password-strength-zxcvbn.md.
 */
export default function RegistrationForm() {
  const [firstName, setFirstName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<FieldError>(null);

  const router = useRouter();
  const searchParams = useSearchParams();

  const firstNameId = useId();
  const emailId = useId();
  const passwordId = useId();
  const confirmId = useId();

  // Gate de submit: la evaluación zxcvbn del meter (debounced) no alcanza;
  // acá evaluamos en vivo para no habilitar el botón con score insuficiente.
  const strength = useMemo(
    () =>
      password.length > 0
        ? checkPasswordStrength(password, [email, firstName])
        : null,
    [password, email, firstName],
  );

  const mismatch =
    password.length > 0 && confirm.length > 0 && password !== confirm;

  const scoreOk = strength !== null && strength.score >= MIN_CLIENT_SCORE;
  const lengthOk =
    password.length >= PASSWORD_MIN && password.length <= PASSWORD_MAX;

  const canSubmit =
    !submitting &&
    email.trim().length > 0 &&
    lengthOk &&
    scoreOk &&
    confirm.length > 0 &&
    !mismatch;

  const handleSubmit = useCallback(
    (event: FormEvent) => {
      event.preventDefault();
      if (!canSubmit) return;
      setSubmitting(true);
      setError(null);
      setFieldError(null);
      authService
        .register({
          email: email.trim().toLowerCase(),
          password,
          first_name: firstName.trim() || undefined,
        })
        .then(() => {
          gooeyToast.success("Cuenta creada. ¡Bienvenido!");
          const target = safeRedirectTarget(searchParams.get("from"), "/");
          router.replace(target);
        })
        .catch((err: unknown) => {
          const described = describeRegisterError(err);
          setError(described.message);
          setFieldError(described.field);
        })
        .finally(() => setSubmitting(false));
    },
    [canSubmit, email, password, firstName, router, searchParams],
  );

  return (
    <Box
      width="full"
      maxW="400px"
      p={8}
      borderRadius="lg"
      borderWidth="1px"
      borderColor="border"
      bg="bg.panel"
    >
      <form onSubmit={handleSubmit} noValidate>
        <Stack gap={6} width="full">
          <Heading as="h1" fontSize="2xl" textAlign="center">
            Crear cuenta
          </Heading>
          <Text color="fg.muted" textAlign="center" fontSize="sm">
            Registrate para ver tus pedidos, presupuestos y entregas.
          </Text>

          {error && (
            <Alert.Root status="error" data-testid="register-error">
              <Alert.Content>
                <Alert.Description fontSize="sm">{error}</Alert.Description>
              </Alert.Content>
            </Alert.Root>
          )}

          <Field.Root invalid={fieldError === "email"}>
            <Field.Label htmlFor={emailId} fontSize="sm">
              Email
            </Field.Label>
            <Input
              id={emailId}
              data-testid="register-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="tu@email.com"
            />
            <Field.ErrorText>
              {fieldError === "email"
                ? "Ese email ya tiene una cuenta. Entrá o recuperá tu contraseña."
                : undefined}
            </Field.ErrorText>
          </Field.Root>

          <Field.Root>
            <Field.Label htmlFor={firstNameId} fontSize="sm">
              Nombre (opcional)
            </Field.Label>
            <Input
              id={firstNameId}
              data-testid="register-first-name"
              type="text"
              autoComplete="given-name"
              value={firstName}
              maxLength={60}
              onChange={(e) => setFirstName(e.target.value)}
              placeholder="Tu nombre"
            />
          </Field.Root>

          <Field.Root>
            <Field.Label htmlFor={passwordId} fontSize="sm">
              Contraseña
            </Field.Label>
            <Input
              id={passwordId}
              data-testid="register-password"
              type="password"
              autoComplete="new-password"
              value={password}
              maxLength={PASSWORD_MAX}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Al menos 8 caracteres"
            />
            <PasswordStrengthMeter
              value={password}
              identity={[email, firstName]}
            />
          </Field.Root>

          <Field.Root invalid={mismatch}>
            <Field.Label htmlFor={confirmId} fontSize="sm">
              Repetir contraseña
            </Field.Label>
            <Input
              id={confirmId}
              data-testid="register-confirm"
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
            colorPalette="brand"
            size="lg"
            width="full"
            loading={submitting}
            disabled={!canSubmit}
          >
            Crear cuenta
          </Button>

          <Text fontSize="sm" color="fg.muted" textAlign="center">
            ¿Ya tenés una cuenta?{" "}
            <Link asChild fontSize="sm">
              <a
                href={
                  searchParams.get("from")
                    ? `/login?from=${encodeURIComponent(
                        searchParams.get("from") ?? "",
                      )}`
                    : "/login"
                }
              >
                Entrá
              </a>
            </Link>
          </Text>
        </Stack>
      </form>
    </Box>
  );
}
