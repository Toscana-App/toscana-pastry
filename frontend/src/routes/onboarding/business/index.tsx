
import { useState } from "react";
import { useRouter } from "@/router/navigation";
import { Box, Button, Stack } from "@chakra-ui/react";
import {
  FieldStep,
  OnboardingHeader,
  OnboardingShell,
  StepHeader,
  StepTransition,
  useStepper,
} from "@/modules/onboarding";
import {
  CITY_ERROR,
  DNI_ERROR,
  LAST_NAME_ERROR,
  MAX_CITY,
  MAX_LAST_NAME,
  MAX_NAME,
  MAX_STREET,
  NAME_ERROR,
  STREET_ERROR,
  cleanDni,
} from "@/lib/business";
import { ApiError, applyForBusiness } from "@/lib/api";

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

function BusinessOnboardingPage() {
  const router = useRouter();
  const [firstName, setFirstName] = useState("");
  const [firstNameTouched, setFirstNameTouched] = useState(false);
  const [lastName, setLastName] = useState("");
  const [lastNameTouched, setLastNameTouched] = useState(false);
  const [dni, setDni] = useState("");
  const [dniTouched, setDniTouched] = useState(false);
  const [street, setStreet] = useState("");
  const [streetTouched, setStreetTouched] = useState(false);
  const [city, setCity] = useState("");
  const [cityTouched, setCityTouched] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const trimmedFirst = firstName.trim();
  const trimmedLast = lastName.trim();
  const trimmedStreet = street.trim();
  const trimmedCity = city.trim();
  const dniClean = cleanDni(dni);

  const stepper = useStepper([
    {
      id: "datos",
      isValid:
        trimmedFirst.length > 0 &&
        trimmedFirst.length <= MAX_NAME &&
        trimmedLast.length > 0 &&
        trimmedLast.length <= MAX_LAST_NAME &&
        dniClean !== null &&
        trimmedStreet.length > 0 &&
        trimmedStreet.length <= MAX_STREET &&
        trimmedCity.length > 0 &&
        trimmedCity.length <= MAX_CITY,
    },
  ]);

  const firstNameError =
    firstNameTouched &&
    (trimmedFirst.length === 0 || trimmedFirst.length > MAX_NAME)
      ? NAME_ERROR
      : null;
  const lastNameError =
    lastNameTouched &&
    (trimmedLast.length === 0 || trimmedLast.length > MAX_LAST_NAME)
      ? LAST_NAME_ERROR
      : null;
  const dniError = dniTouched && dniClean === null ? DNI_ERROR : null;
  const streetError =
    streetTouched &&
    (trimmedStreet.length === 0 || trimmedStreet.length > MAX_STREET)
      ? STREET_ERROR
      : null;
  const cityError =
    cityTouched &&
    (trimmedCity.length === 0 || trimmedCity.length > MAX_CITY)
      ? CITY_ERROR
      : null;

  const submit = async () => {
    if (submitting) return;
    if (dniClean === null) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      await applyForBusiness({
        first_name: trimmedFirst,
        last_name: trimmedLast,
        dni: dniClean,
        street_line_1: trimmedStreet,
        city: trimmedCity,
      });
      router.replace("/onboarding/business/status");
    } catch (error) {
      setSubmitting(false);
      if (error instanceof ApiError) {
        setSubmitError(error.message);
        return;
      }
      setSubmitError("No pudimos enviar tu solicitud. Probá de nuevo.");
    }
  };

  return (
    <OnboardingShell
      header={<OnboardingHeader step={1} total={1} />}
    >
      <StepTransition stepKey={stepper.index}>
        <Stack gap="24px">
          <StepHeader
            eyebrow="Local comercial"
            title="Datos del representante"
          />
          <FieldStep
            label="Nombre"
            value={firstName}
            onChange={(value) => {
              setFirstName(value);
              setFirstNameTouched(true);
            }}
            error={firstNameError}
            placeholder="Ej: Gaspar"
            maxLength={MAX_NAME}
          />
          <FieldStep
            label="Apellido"
            value={lastName}
            onChange={(value) => {
              setLastName(value);
              setLastNameTouched(true);
            }}
            error={lastNameError}
            placeholder="Ej: Spalla"
            maxLength={MAX_LAST_NAME}
          />
          <FieldStep
            label="DNI"
            value={dni}
            onChange={(value) => {
              setDni(value);
              setDniTouched(true);
            }}
            error={dniError}
            placeholder="Ej: 35161234"
            inputMode="numeric"
            maxLength={8}
          />
          <FieldStep
            label="Calle y número"
            value={street}
            onChange={(value) => {
              setStreet(value);
              setStreetTouched(true);
            }}
            error={streetError}
            placeholder="Ej: Av. Belgrano 1234"
            maxLength={MAX_STREET}
          />
          <FieldStep
            label="Ciudad"
            value={city}
            onChange={(value) => {
              setCity(value);
              setCityTouched(true);
            }}
            error={cityError}
            placeholder="Ej: Río Tercero"
            maxLength={MAX_CITY}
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
              disabled={!stepper.canProceed || submitting}
              onClick={() => void submit()}
            >
              Enviar solicitud
            </Button>
            <Button
              {...backButtonProps()}
              disabled={submitting}
              onClick={() => router.push("/onboarding/choice")}
            >
              Atrás
            </Button>
          </Stack>
        </Stack>
      </StepTransition>
    </OnboardingShell>
  );
}

import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/onboarding/business")({
  errorComponent: RouteErrorFallback,
  component: BusinessOnboardingPage,
});
