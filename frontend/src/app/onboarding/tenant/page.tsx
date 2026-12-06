"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Button, Stack } from "@chakra-ui/react";
import { gooeyToast } from "goey-toast";
import {
  FieldStep,
  OnboardingFooter,
  OnboardingHeader,
  OnboardingShell,
  StepHeader,
  StepTransition,
  useStepper,
} from "@/modules/onboarding";
import { ApiError, createTenant, getTenant } from "@/lib/api";

const NAME_MAX = 120;
const CITY_MAX = 120;
const NAME_ERROR = "Ingresá el nombre de tu negocio.";

export default function TenantOnboardingPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [name, setName] = useState("");
  const [nameError, setNameError] = useState<string | null>(null);
  const [city, setCity] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const trimmedName = name.trim();
  const stepper = useStepper([
    {
      id: "name",
      isValid: trimmedName.length > 0 && trimmedName.length <= NAME_MAX,
    },
    { id: "city", isValid: city.trim().length <= CITY_MAX },
  ]);

  useEffect(() => {
    let cancelled = false;
    const checkTenant = async () => {
      try {
        await getTenant();
        if (!cancelled) router.replace("/");
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ApiError && error.status === 404) {
          setReady(true);
          return;
        }
        router.replace("/login");
      }
    };
    void checkTenant();
    return () => {
      cancelled = true;
    };
  }, [router]);

  const handleNameChange = (value: string) => {
    setName(value);
    const trimmed = value.trim();
    setNameError(
      trimmed.length === 0 || trimmed.length > NAME_MAX ? NAME_ERROR : null,
    );
  };

  const handleCityChange = (value: string) => {
    setCity(value.slice(0, CITY_MAX));
  };

  const complete = async (cityValue: string | null) => {
    if (submitting) return;
    setSubmitting(true);
    try {
      await createTenant({ name: trimmedName, city: cityValue });
      gooeyToast.success("¡Todo listo!", {
        description: "Tu negocio quedó configurado.",
      });
      router.replace("/");
    } catch (error) {
      setSubmitting(false);
      if (error instanceof ApiError && error.status === 409) {
        router.replace("/");
        return;
      }
      gooeyToast.error("No pudimos guardar tu negocio. Probá de nuevo.");
    }
  };

  if (!ready) return null;

  return (
    <OnboardingShell
      header={<OnboardingHeader step={stepper.index + 1} total={2} />}
      footer={<OnboardingFooter onSkip={() => router.replace("/")} />}
    >
      <StepTransition stepKey={stepper.index}>
        <Stack gap="24px">
          {stepper.index === 0 ? (
            <>
              <StepHeader
                eyebrow="Paso 1 · Tu negocio"
                title="¿Cómo se llama tu negocio?"
                subtitle="Lo usamos para personalizar tus presupuestos y tus pedidos. Podés cambiarlo cuando quieras."
              />
              <FieldStep
                label="Nombre del negocio"
                value={name}
                onChange={handleNameChange}
                error={nameError}
                placeholder="Ej: Repostería La Flor"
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
          ) : (
            <>
              <StepHeader
                eyebrow="Paso 2 · Ciudad"
                title="¿En qué ciudad está tu local?"
                subtitle="La mostramos en los pedidos para dejar clara la entrega. Es opcional."
              />
              <FieldStep
                label="Ciudad"
                value={city}
                onChange={handleCityChange}
                placeholder="Ej: Río Tercero"
                maxLength={CITY_MAX}
                optional
              />
              <Stack gap="8px">
                <Button
                  minH="44px"
                  borderRadius="lg"
                  disabled={submitting}
                  onClick={() => void complete(null)}
                  data-testid="tenant-skip-step"
                  variant="ghost"
                  color="fg.muted"
                >
                  Saltar este paso
                </Button>
                <Button
                  colorPalette="brand"
                  minH="44px"
                  borderRadius="lg"
                  disabled={submitting}
                  onClick={() => void complete(city.trim() || null)}
                >
                  Listo, empezar
                </Button>
                <Button
                  minH="44px"
                  borderRadius="lg"
                  variant="ghost"
                  color="fg.muted"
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