
import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter } from "@/router/navigation";
import { Box, Button, Stack } from "@chakra-ui/react";
import { gooeyToast } from "goey-toast";
import {
  FieldStep,
  OnboardingHeader,
  OnboardingShell,
  StepHeader,
  StepTransition,
  useStepper,
} from "@/modules/onboarding";
import { WheelPicker, type WheelOption } from "@/modules/onboarding/components/WheelPicker";
import { composeBirthdate, isCalendarValid } from "@/modules/onboarding/lib/birthdate";
import { normalizePhoneE164 } from "@/lib/phone";
import { ApiError, getMyProfile, updateMyProfile } from "@/lib/api";
import { createMyAddress } from "@/services/ordersService";

const NAME_MAX = 60;
const NAME_ERROR = "Ingresá tu nombre.";
const LASTNAME_ERROR = "Ingresá tu apellido.";
const BIRTHDATE_MISSING = "Ingresá tu fecha de nacimiento.";
const BIRTHDATE_INVALID = "Ingresá una fecha válida.";
const PHONE_ERROR = "Ingresá un teléfono válido.";
const STREET_ERROR = "Ingresá la calle.";
const CITY_ERROR = "Ingresá la ciudad.";
const SUBMIT_ERROR = "No pudimos guardar tu perfil. Probá de nuevo.";
const MIN_BIRTH_YEAR = 1920;

const MONTHS: WheelOption[] = [
  "enero",
  "febrero",
  "marzo",
  "abril",
  "mayo",
  "junio",
  "julio",
  "agosto",
  "septiembre",
  "octubre",
  "noviembre",
  "diciembre",
].map((label, index) => ({ value: index + 1, label }));

const DAYS: WheelOption[] = Array.from({ length: 31 }, (_, index) => ({
  value: index + 1,
  label: String(index + 1),
}));

function backButtonProps() {
  return {
    variant: "surface" as const,
    bg: "bg.panel",
    color: "fg",
    shadowColor: "border",
    _hover: { bg: "bg.muted" },
    minH: "44px",
    borderRadius: "lg",
  };
}

// El contenido va dentro de <Suspense>: Next 16 bloquea `new Date()` durante
// el prerender de Client Components; con el boundary, el cuerpo (y el cálculo
// del año actual) solo se evalúa en el cliente.
function PersonalOnboardingPage() {
  return (
    <Suspense fallback={null}>
      <PersonalOnboardingForm />
    </Suspense>
  );
}

function PersonalOnboardingForm() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [firstName, setFirstName] = useState("");
  const [firstNameTouched, setFirstNameTouched] = useState(false);
  const [lastName, setLastName] = useState("");
  const [lastNameTouched, setLastNameTouched] = useState(false);
  const [day, setDay] = useState<number | null>(null);
  const [month, setMonth] = useState<number | null>(null);
  const [year, setYear] = useState<number | null>(null);
  const [phone, setPhone] = useState("");
  const [phoneTouched, setPhoneTouched] = useState(false);
  const [street, setStreet] = useState("");
  const [city, setCity] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const years = useMemo<WheelOption[]>(() => {
    const current = new Date().getFullYear();
    return Array.from({ length: current - MIN_BIRTH_YEAR + 1 }, (_, index) => {
      const value = current - index;
      return { value, label: String(value) };
    });
  }, []);

  const trimmedFirst = firstName.trim();
  const trimmedLast = lastName.trim();
  const birthdateIso = composeBirthdate(day, month, year);
  const birthdateComplete = day !== null && month !== null && year !== null;
  const birthdateValid = birthdateComplete && isCalendarValid(birthdateIso ?? "");
  // Misma normalización que el checkout (src/lib/phone): E.164 o null.
  const phoneE164 = normalizePhoneE164(phone);

  const stepper = useStepper([
    {
      id: "name",
      isValid:
        trimmedFirst.length > 0 &&
        trimmedFirst.length <= NAME_MAX &&
        trimmedLast.length > 0 &&
        trimmedLast.length <= NAME_MAX,
    },
    { id: "birthdate", isValid: birthdateValid },
    { id: "phone", isValid: phoneE164 !== null },
    { id: "address", isValid: true },
  ]);

  useEffect(() => {
    let cancelled = false;
    const checkProfile = async () => {
      try {
        const profile = await getMyProfile();
        if (cancelled) return;
        if (profile.onboarding_complete) {
          router.replace("/");
          return;
        }
        setReady(true);
      } catch {
        if (!cancelled) router.replace("/login");
      }
    };
    void checkProfile();
    return () => {
      cancelled = true;
    };
  }, [router]);

  const firstNameError =
    firstNameTouched &&
    (trimmedFirst.length === 0 || trimmedFirst.length > NAME_MAX)
      ? NAME_ERROR
      : null;
  const lastNameError =
    lastNameTouched &&
    (trimmedLast.length === 0 || trimmedLast.length > NAME_MAX)
      ? LASTNAME_ERROR
      : null;
  const birthdateError = !birthdateComplete
    ? BIRTHDATE_MISSING
    : !birthdateValid
      ? BIRTHDATE_INVALID
      : null;
  const phoneError =
    phoneTouched && phoneE164 === null ? PHONE_ERROR : null;
  const addressPartial =
    (street.trim().length > 0) !== (city.trim().length > 0);
  const streetError = addressPartial && street.trim().length === 0 ? STREET_ERROR : null;
  const cityError = addressPartial && city.trim().length === 0 ? CITY_ERROR : null;

  const complete = async () => {
    if (submitting) return;
    if (phoneE164 === null) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await updateMyProfile({
        first_name: trimmedFirst,
        last_name: trimmedLast,
        birthdate: birthdateIso ?? undefined,
        phone: phoneE164,
      });
      if (street.trim().length > 0 && city.trim().length > 0) {
        await createMyAddress({
          street_line_1: street.trim(),
          city: city.trim(),
        });
      }
      gooeyToast.success("¡Todo listo!", {
        description: "Tu perfil quedó configurado.",
      });
      router.replace("/");
    } catch (error) {
      setSubmitting(false);
      if (error instanceof ApiError && error.status === 422) {
        setSubmitError(error.message);
        return;
      }
      gooeyToast.error(SUBMIT_ERROR);
    }
  };

  if (!ready) return null;

  return (
    <OnboardingShell
      header={<OnboardingHeader step={stepper.index + 1} total={4} />}
    >
      <StepTransition stepKey={stepper.index}>
        <Stack gap="24px">
          {stepper.index === 0 && (
            <>
              <StepHeader eyebrow="Paso 1 · Tu nombre" title="Nombre y apellido" />
              <FieldStep
                label="Nombre"
                value={firstName}
                onChange={(value) => {
                  setFirstName(value);
                  setFirstNameTouched(true);
                }}
                error={firstNameError}
                placeholder="Ej: Gaspar"
                maxLength={NAME_MAX}
              />
              <FieldStep
                label="Apellido"
                value={lastName}
                onChange={(value) => {
                  setLastName(value);
                  setLastNameTouched(true);
                }}
                error={lastNameError}
                placeholder="Ej: González"
                maxLength={NAME_MAX}
              />
              <Button
                colorPalette="brand"
                minH="44px"
                borderRadius="lg"
                disabled={!stepper.canProceed || submitting}
                onClick={() => stepper.next()}
              >
                Continuar
              </Button>
            </>
          )}

          {stepper.index === 1 && (
            <>
              <StepHeader
                eyebrow="Paso 2 · Tu fecha"
                title="Fecha de nacimiento"
              />
              <Stack gap="16px">
                <WheelPicker
                  label="Día"
                  options={DAYS}
                  value={day}
                  onChange={(value) => setDay(Number(value))}
                />
                <WheelPicker
                  label="Mes"
                  options={MONTHS}
                  value={month}
                  onChange={(value) => setMonth(Number(value))}
                />
                <WheelPicker
                  label="Año"
                  options={years}
                  value={year}
                  onChange={(value) => setYear(Number(value))}
                />
              </Stack>
              {birthdateError && (
                <Box
                  role="alert"
                  aria-live="polite"
                  color="fg.error"
                  fontSize="sm"
                  data-testid="wheel-error"
                >
                  {birthdateError}
                </Box>
              )}
              <Stack gap="8px">
                <Button
                  colorPalette="brand"
                  minH="44px"
                  borderRadius="lg"
                  disabled={!stepper.canProceed || submitting}
                  onClick={() => stepper.next()}
                >
                  Continuar
                </Button>
                <Button
                  {...backButtonProps()}
                  disabled={submitting}
                  onClick={() => stepper.back()}
                >
                  Atrás
                </Button>
              </Stack>
            </>
          )}

          {stepper.index === 2 && (
            <>
              <StepHeader eyebrow="Paso 3 · Contacto" title="Teléfono" />
              <FieldStep
                label="Teléfono"
                value={phone}
                onChange={(value) => {
                  setPhone(value);
                  setPhoneTouched(true);
                }}
                error={phoneError}
                placeholder="Ej: 3571 499595"
                inputMode="tel"
                maxLength={20}
              />
              <Stack gap="8px">
                <Button
                  colorPalette="brand"
                  minH="44px"
                  borderRadius="lg"
                  disabled={!stepper.canProceed || submitting}
                  onClick={() => stepper.next()}
                >
                  Continuar
                </Button>
                <Button
                  {...backButtonProps()}
                  disabled={submitting}
                  onClick={() => stepper.back()}
                >
                  Atrás
                </Button>
              </Stack>
            </>
          )}

          {stepper.index === 3 && (
            <>
              <StepHeader eyebrow="Paso 4 · Opcional" title="Dirección de entrega" />
              <FieldStep
                label="Calle y número"
                value={street}
                onChange={(value) => setStreet(value.slice(0, 120))}
                error={streetError}
                placeholder="Ej: Av. Belgrano 1234"
                maxLength={120}
                optional
              />
              <FieldStep
                label="Ciudad"
                value={city}
                onChange={(value) => setCity(value.slice(0, 120))}
                error={cityError}
                placeholder="Ej: Río Tercero"
                maxLength={120}
                optional
              />
              {submitError && (
                <Box
                  role="alert"
                  aria-live="polite"
                  color="fg.error"
                  fontSize="sm"
                  data-testid="submit-error"
                >
                  {submitError}
                </Box>
              )}
              <Stack gap="8px">
                <Button
                  colorPalette="brand"
                  minH="44px"
                  borderRadius="lg"
                  disabled={submitting || addressPartial}
                  onClick={() => void complete()}
                >
                  Listo, empezar
                </Button>
                <Button
                  {...backButtonProps()}
                  disabled={submitting}
                  onClick={() => stepper.back()}
                >
                  Atrás
                </Button>
              </Stack>
            </>
          )}
        </Stack>
      </StepTransition>
    </OnboardingShell>
  );
}

import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/onboarding/personal")({
  errorComponent: RouteErrorFallback,
  component: PersonalOnboardingPage,
});
