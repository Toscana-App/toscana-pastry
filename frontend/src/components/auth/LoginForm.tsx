"use client"

import {
  useCallback,
  useEffect,
  useId,
  useRef,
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
  Separator,
  Stack,
  Text,
} from "@chakra-ui/react";
import { useRouter, useSearchParams } from "next/navigation";
import { authService } from "@/services/authService";
import {
  ApiError,
  getMyBusinessApplication,
  getMyProfile,
  getTenant,
} from "@/lib/api";
import { gooeyToast } from "goey-toast";
import { GoogleIcon } from "@/components/ui/google-icon";
import {
  postLoginTarget,
  resolvePostLoginRoute,
  safeRedirectTarget,
} from "@/lib/portalRoutes";
import { useAuth } from "@/contexts/AuthContext";
import type { GoogleGsiCredentialResponse } from "@/types/google";

const describeApiError = (error: unknown): string => {
  if (error instanceof ApiError && error.status >= 500)
    return "Algo salió mal en el servidor. Intenta de nuevo.";
  if (error instanceof Error && error.message) return error.message;
  return "Intenta de nuevo.";
};

/** RF-P1-22/D3: hint genérico idéntico ante CUALQUIER 401 de verificación
 *  (email inexistente / password mal / cuenta solo-Google — anti-enumeración). */
const GENERIC_401_HINT = "Email o contraseña incorrectos.";

/** RNF-P1-14: el countdown de lockout vive en sessionStorage (nunca
 *  localStorage), por email normalizado; sobrevive a reload. */
const LOCKOUT_KEY_PREFIX = "login-lockout:";

const lockoutKey = (email: string) =>
  LOCKOUT_KEY_PREFIX + email.trim().toLowerCase();

function readLockoutSeconds(email: string): number {
  try {
    const raw = window.sessionStorage.getItem(lockoutKey(email));
    if (!raw) return 0;
    const remaining = Math.ceil((Number(raw) - Date.now()) / 1000);
    return remaining > 0 ? remaining : 0;
  } catch {
    return 0;
  }
}

function formatMmSs(totalSeconds: number): string {
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

const GIS_RETRY_ATTEMPTS = 20;
const GIS_RETRY_DELAY_MS = 150;

const NO_ACCOUNT_FALLBACK =
  "No pudimos vincular tu cuenta de Google. Volvé a intentar.";

export default function LoginForm({
  googleClientId,
  devEmailLogin = false,
}: {
  googleClientId?: string;
  devEmailLogin?: boolean;
}) {
  const [gsiReady, setGsiReady] = useState(false);
  const [nonce, setNonce] = useState<string | null>(null);
  const [googleError, setGoogleError] = useState<string | null>(null);
  const [signingIn, setSigningIn] = useState(false);
  const [email, setEmail] = useState("");
  const [loggingInEmail, setLoggingInEmail] = useState(false);
  const [awaitingGoogleRelink, setAwaitingGoogleRelink] = useState(false);
  const [pwEmail, setPwEmail] = useState("");
  const [pwPassword, setPwPassword] = useState("");
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwSubmitting, setPwSubmitting] = useState(false);
  const [lockSeconds, setLockSeconds] = useState(0);
  // Guardia de doble submit (ref = síncrona): el estado pwSubmitting es
  // asincrónico y un doble click en la misma tick lo vería stale.
  const pwSubmitInFlight = useRef(false);
  const buttonRef = useRef<HTMLDivElement | null>(null);
  const emailId = useId();
  const pwEmailId = useId();
  const pwPasswordId = useId();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refresh, isAuthenticated } = useAuth();

  useEffect(() => {
    if (!googleClientId) return;
    let cancelled = false;
    let attempts = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const probe = () => {
      if (cancelled) return;
      if (window.google?.accounts?.id) {
        setGsiReady(true);
        return;
      }
      attempts += 1;
      if (attempts >= GIS_RETRY_ATTEMPTS) {
        setGoogleError(
          "No pudimos cargar el acceso con Google. Recargá la página.",
        );
        return;
      }
      timer = setTimeout(probe, GIS_RETRY_DELAY_MS);
    };

    probe();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [googleClientId]);

  useEffect(() => {
    if (!gsiReady || !googleClientId) return;
    let cancelled = false;
    authService
      .fetchGoogleNonce()
      .then(({ nonce }) => {
        if (!cancelled) setNonce(nonce);
      })
      .catch(() => {
        if (!cancelled)
          setGoogleError(
            "No pudimos preparar el acceso con Google. Recargá la página.",
          );
      });
    return () => {
      cancelled = true;
    };
  }, [gsiReady, googleClientId]);

  const handleCredential = useCallback(
    async (response: GoogleGsiCredentialResponse) => {
      setSigningIn(true);
      setGoogleError(null);
      setAwaitingGoogleRelink(false);
      try {
        if (isAuthenticated) {
          const data =
            await authService.linkGoogleCredential(response.credential);
          gooeyToast.success("Cuenta de Google enlazada.");
          await refresh();
          const target = safeRedirectTarget(
            searchParams.get("from"),
            postLoginTarget(data.role),
          );
          const route = await resolvePostLoginRoute(data.role, target, {
            getTenant,
            getMyProfile,
            getMyBusinessApplication,
          });
          router.replace(route);
          return;
        }
        const data = await authService.loginWithGoogleCredential(
          response.credential,
        );
        gooeyToast.success("¡Sesión iniciada!");
        await refresh();
        const target = safeRedirectTarget(
          searchParams.get("from"),
          postLoginTarget(data.role),
        );
        const route = await resolvePostLoginRoute(data.role, target, {
          getTenant,
          getMyProfile,
          getMyBusinessApplication,
        });
        router.replace(route);
      } catch (error) {
        if (isAuthenticated) {
          if (error instanceof ApiError && error.status === 409) {
            const detail = (
              error.payload as
                | { detail?: { message?: string; state?: string } }
                | null
            )?.detail;
            setGoogleError(detail?.message ?? describeApiError(error));
          } else {
            setGoogleError(describeApiError(error));
          }
          return;
        }
        if (error instanceof ApiError && error.status === 409) {
          const detail = (
            error.payload as
              | { detail?: { message?: string; state?: string } }
              | null
          )?.detail;
          if (
            detail &&
            (detail.state === "no_account" || detail.state === "link_pending")
          ) {
            setGoogleError(detail.message ?? NO_ACCOUNT_FALLBACK);
          } else {
            setGoogleError(NO_ACCOUNT_FALLBACK);
          }
        } else if (error instanceof ApiError && error.status === 401) {
          setGoogleError(
            "No pudimos validar tu cuenta de Google. Volvé a intentar.",
          );
        } else {
          gooeyToast.error("¡Ups! No se pudo iniciar sesión con Google", {
            description: describeApiError(error),
          });
        }
      } finally {
        setSigningIn(false);
      }
    },
    [refresh, router, searchParams, isAuthenticated],
  );

  const handleEmailLogin = useCallback(
    async (event: FormEvent) => {
      event.preventDefault();
      const trimmed = email.trim();
      if (!trimmed || loggingInEmail) return;
      setLoggingInEmail(true);
      setGoogleError(null);
      try {
        await authService.loginWithEmail(trimmed);
        setEmail("");
        setAwaitingGoogleRelink(true);
        await refresh();
      } catch (error) {
        setGoogleError(describeApiError(error));
      } finally {
        setLoggingInEmail(false);
      }
    },
    [email, loggingInEmail, refresh],
  );

  // Lockout persistido (RNF-P1-14): se relee en el onChange del email
  // (derivación en el event, no en un effect — evita cascading renders).

  // Tick del countdown: 1 s; al llegar a 0 limpia la persistencia.
  useEffect(() => {
    if (lockSeconds <= 0) return;
    const timer = setTimeout(() => {
      setLockSeconds((seconds) => {
        const next = Math.max(0, seconds - 1);
        if (next === 0) {
          try {
            window.sessionStorage.removeItem(lockoutKey(pwEmail));
          } catch {
            // sin storage: el countdown muere con la página
          }
        }
        return next;
      });
    }, 1000);
    return () => clearTimeout(timer);
  }, [lockSeconds, pwEmail]);

  const handlePasswordLogin = useCallback(
    async (event: FormEvent) => {
      event.preventDefault();
      const trimmed = pwEmail.trim();
      if (
        !trimmed ||
        !pwPassword ||
        pwSubmitInFlight.current ||
        lockSeconds > 0
      )
        return;
      pwSubmitInFlight.current = true;
      setPwSubmitting(true);
      setPwError(null);
      try {
        const data = await authService.loginWithPassword(
          trimmed,
          pwPassword,
        );
        setPwPassword("");
        await refresh();
        const target = safeRedirectTarget(
          searchParams.get("from"),
          postLoginTarget(data.role),
        );
        const route = await resolvePostLoginRoute(data.role, target, {
          getTenant,
          getMyProfile,
          getMyBusinessApplication,
        });
        router.replace(route);
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) {
          // RF-P1-22/D3: hint genérico idéntico para todo 401.
          setPwError(GENERIC_401_HINT);
        } else if (error instanceof ApiError && error.status === 429) {
          // RF-P1-21/22: el Retry-After del servidor es la fuente de verdad
          // del countdown (un 429 nuevo reinicia el lockout FE).
          const retryAfter = error.retryAfter ?? 0;
          try {
            window.sessionStorage.setItem(
              lockoutKey(trimmed),
              String(Date.now() + retryAfter * 1000),
            );
          } catch {
            // sin storage: countdown solo en memoria
          }
          setLockSeconds(retryAfter);
        } else {
          setPwError(describeApiError(error));
        }
      } finally {
        pwSubmitInFlight.current = false;
        setPwSubmitting(false);
      }
    },
    [
      pwEmail,
      pwPassword,
      lockSeconds,
      refresh,
      router,
      searchParams,
    ],
  );

  useEffect(() => {
    if (!gsiReady || !nonce || !googleClientId || !buttonRef.current) return;
    const id = window.google?.accounts?.id;
    if (!id) return;
    id.initialize({
      client_id: googleClientId,
      callback: (response) => {
        void handleCredential(response);
      },
      auto_select: false,
      cancel_on_tap_outside: true,
      nonce,
    });
    id.renderButton(buttonRef.current, {
      theme: "outline",
      size: "large",
      text: "continue_with",
      width: "auto",
    });
  }, [gsiReady, nonce, googleClientId, handleCredential]);

  return (
    <Box
      width="100%"
      maxW="400px"
      p={8}
      borderRadius="lg"
      borderWidth="1px"
      borderColor="border"
      boxShadow="lg"
      bg="bg.panel"
    >
      <Stack gap={6} align="center">
        <Heading as="h1" fontSize="2xl">
          Iniciar sesión
        </Heading>
        <Text color="fg.muted" textAlign="center">
          Continúa con tu cuenta de Google
        </Text>
        <Separator />

        {googleClientId ? (
          <>
            <Box
              ref={buttonRef}
              width="full"
              minH={12}
              display="flex"
              justifyContent="center"
            >
              {signingIn && (
                <Text fontSize="sm" color="fg.muted">
                  Iniciando sesión…
                </Text>
              )}
            </Box>
            {googleError && (
              <Alert.Root status="error" width="full" borderRadius="md">
                <Alert.Content>
                  <Alert.Description fontSize="sm">
                    {googleError}
                  </Alert.Description>
                </Alert.Content>
              </Alert.Root>
            )}
            {awaitingGoogleRelink && (
              <Text
                data-testid="awaiting-google-relink"
                color="fg.muted"
                textAlign="center"
                fontSize="sm"
                width="full"
              >
                Ahora volvé a ingresar con Google para enlazar tu cuenta.
              </Text>
            )}
          </>
        ) : (
          <Stack gap={2} width="full" align="center">
            <Box opacity={0.5}>
              <GoogleIcon />
            </Box>
            <Text color="fg.muted" textAlign="center" fontSize="sm">
              Acceso con Google no configurado
            </Text>
          </Stack>
        )}

        <Separator />

        {!isAuthenticated && (
          <form onSubmit={handlePasswordLogin} noValidate>
            <Stack gap={3} width="full">
              <Text fontSize="sm" color="fg.muted" textAlign="center">
                o con email y contraseña
              </Text>
              {lockSeconds > 0 && (
                <Alert.Root
                  status="error"
                  data-testid="login-lockout"
                  width="full"
                  borderRadius="md"
                >
                  <Alert.Content>
                    <Alert.Description fontSize="sm">
                      Demasiados intentos fallidos. Volvé a intentar en{" "}
                      {formatMmSs(lockSeconds)}
                    </Alert.Description>
                  </Alert.Content>
                </Alert.Root>
              )}
              {pwError && (
                <Alert.Root
                  status="error"
                  data-testid="login-error"
                  width="full"
                  borderRadius="md"
                >
                  <Alert.Content>
                    <Alert.Description fontSize="sm">
                      {pwError}
                    </Alert.Description>
                  </Alert.Content>
                </Alert.Root>
              )}
              <Field.Root width="full">
                <Field.Label htmlFor={pwEmailId} fontSize="sm">
                  Email
                </Field.Label>
                <Input
                  id={pwEmailId}
                  data-testid="login-email"
                  type="email"
                  autoComplete="email"
                  placeholder="tu@email.com"
                  value={pwEmail}
                  onChange={(event) => {
                    setPwEmail(event.target.value);
                    setLockSeconds(readLockoutSeconds(event.target.value));
                    setPwError(null);
                  }}
                  required
                />
              </Field.Root>
              <Field.Root width="full">
                <Field.Label htmlFor={pwPasswordId} fontSize="sm">
                  Contraseña
                </Field.Label>
                <Input
                  id={pwPasswordId}
                  data-testid="login-password"
                  type="password"
                  autoComplete="current-password"
                  value={pwPassword}
                  onChange={(event) => {
                    setPwPassword(event.target.value);
                    setPwError(null);
                  }}
                  required
                />
              </Field.Root>
              <Button
                type="submit"
                data-testid="login-submit"
                size="lg"
                width="full"
                disabled={
                  !pwEmail.trim() ||
                  !pwPassword ||
                  lockSeconds > 0 ||
                  pwSubmitting
                }
                loading={pwSubmitting}
                loadingText="Ingresando…"
              >
                Ingresar
              </Button>
            </Stack>
          </form>
        )}

        {devEmailLogin && !isAuthenticated && (
          <form onSubmit={handleEmailLogin} noValidate>
            <Stack gap={3} width="full">
              <Field.Root width="full">
                <Field.Label htmlFor={emailId} fontSize="sm">
                  Email (solo desarrollo)
                </Field.Label>
                <Input
                  id={emailId}
                  data-testid="dev-email-input"
                  type="email"
                  autoComplete="email"
                  placeholder="tu@email.com"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  required
                />
              </Field.Root>
              <Button
                type="submit"
                data-testid="dev-email-submit"
                variant="outline"
                size="lg"
                width="full"
                disabled={!email.trim() || loggingInEmail}
                loading={loggingInEmail}
                loadingText="Ingresando…"
              >
                Ingresar
              </Button>
            </Stack>
          </form>
        )}

        <Stack direction="row" gap={2} justify="center" fontSize="sm">
          <Link asChild color="fg.muted">
            <a href="/recuperar">¿Olvidaste tu contraseña?</a>
          </Link>
          <Text color="fg.muted">·</Text>
          <Link asChild color="fg.muted">
            <a href="/registro">Crear una cuenta</a>
          </Link>
        </Stack>
      </Stack>
    </Box>
  );
}
