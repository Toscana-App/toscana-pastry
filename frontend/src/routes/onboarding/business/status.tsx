
import { useEffect, useState } from "react";
import { useRouter } from "@/router/navigation";
import { Button, Stack, Text } from "@chakra-ui/react";
import {
  OnboardingHeader,
  OnboardingShell,
} from "@/modules/onboarding";
import {
  clearSession,
  getMyBusinessApplication,
} from "@/lib/api";

type StatusState =
  | { kind: "loading" }
  | { kind: "none" }
  | { kind: "pending" }
  | { kind: "rejected" };

function LogoutButton() {
  const router = useRouter();
  return (
    <Button
      variant="surface"
      bg="bg.panel"
      color="fg"
      shadowColor="border"
      _hover={{ bg: "bg.muted" }}
      minH="44px"
      borderRadius="lg"
      onClick={() => {
        clearSession();
        router.replace("/login");
      }}
    >
      Salir
    </Button>
  );
}

function BusinessStatusPage() {
  const router = useRouter();
  const [state, setState] = useState<StatusState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    const checkApplication = async () => {
      try {
        const application = await getMyBusinessApplication();
        if (cancelled) return;
        if (application === null) {
          setState({ kind: "none" });
          router.replace("/onboarding/choice");
          return;
        }
        if (application.status === "rejected") {
          setState({ kind: "rejected" });
          return;
        }
        setState({ kind: "pending" });
      } catch {
        if (cancelled) return;
        router.replace("/login");
      }
    };
    void checkApplication();
    return () => {
      cancelled = true;
    };
  }, [router]);

  if (state.kind === "loading" || state.kind === "none") return null;

  if (state.kind === "rejected") {
    return (
      <OnboardingShell
        header={<OnboardingHeader step={1} total={1} />}
      >
        <Stack gap="24px">
          <Stack gap="8px">
            <Text
              as="h1"
              fontSize="2xl"
              fontWeight="bold"
              lineHeight="tight"
            >
              Tu solicitud fue rechazada
            </Text>
            <Text as="p" fontSize="md" color="fg.muted">
              Podés revisar tus datos y volver a enviar tu solicitud.
            </Text>
          </Stack>
          <Stack gap="8px">
            <Button
              colorPalette="brand"
              minH="44px"
              borderRadius="lg"
              onClick={() => router.push("/onboarding/business")}
            >
              Volver a intentar
            </Button>
            <LogoutButton />
          </Stack>
        </Stack>
      </OnboardingShell>
    );
  }

  return (
    <OnboardingShell
      header={<OnboardingHeader step={1} total={1} />}
    >
      <Stack gap="24px">
        <Stack gap="8px">
          <Text
            as="h1"
            fontSize="2xl"
            fontWeight="bold"
            lineHeight="tight"
          >
            Tu solicitud está en revisión
          </Text>
          <Text as="p" fontSize="md" color="fg.muted">
            Te avisaremos cuando tu cuenta esté lista.
          </Text>
        </Stack>
        <LogoutButton />
      </Stack>
    </OnboardingShell>
  );
}

import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/onboarding/business/status")({
  errorComponent: RouteErrorFallback,
  component: BusinessStatusPage,
});
