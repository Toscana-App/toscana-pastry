
import { useState } from "react";
import { useRouter } from "@/router/navigation";
import { Box, Button, RadioCard, Stack, Text } from "@chakra-ui/react";
import { OnboardingHeader, OnboardingShell } from "@/modules/onboarding";
import {
  BUSINESS_ONBOARDING_HREF,
  PERSONAL_ONBOARDING_HREF,
} from "@/lib/portalRoutes";

type AccountChoice = "personal" | "business";

// Un solo radio para todos los strokes de la pantalla (cards, botón).
const CARD_RADIUS = "8px";

const OPTIONS: { value: AccountChoice; label: string; description: string }[] = [
  {
    value: "personal",
    label: "Consumidor Final",
    description:
      "Orientado a particulares que realizan un pedido. Sin monto mínimo.",
  },
  {
    value: "business",
    label: "Comercio",
    description:
      "Para negocios que incorporan los productos de Toscana. Con monto mínimo de pedido; la verificación final queda sujeta a autorización de la administración de la pastelería.",
  },
];

function ChoiceRadioDot({ selected }: { selected: boolean }) {
  return (
    <Box
      data-testid="choice-radio"
      data-selected={selected ? "true" : "false"}
      flexShrink="0"
      w="22px"
      h="22px"
      borderRadius="full"
      borderWidth="2px"
      borderColor={selected ? "brand.solid" : "border.emphasized"}
      bg="bg.panel"
      display="flex"
      alignItems="center"
      justifyContent="center"
      transition="border-color 150ms ease-out"
      _motionReduce={{ transition: "none" }}
    >
      <Box
        w="12px"
        h="12px"
        borderRadius="full"
        bg="brand.solid"
        transform={selected ? "scale(1)" : "scale(0)"}
        transition="transform 150ms cubic-bezier(0.22, 1, 0.36, 1)"
        _motionReduce={{ transition: "none" }}
      />
    </Box>
  );
}

function OnboardingChoicePage() {
  const router = useRouter();
  const [choice, setChoice] = useState<AccountChoice | null>(null);

  const handleContinue = () => {
    if (choice === "personal") {
      router.push(PERSONAL_ONBOARDING_HREF);
    } else if (choice === "business") {
      router.push(BUSINESS_ONBOARDING_HREF);
    }
  };

  return (
    <OnboardingShell
      header={<OnboardingHeader step={1} total={1} />}
      footer={
        <Box
          as="footer"
          w="100%"
          position="sticky"
          bottom="0"
          zIndex="10"
          bg="bg"
          borderTop="1px"
          borderColor="border"
          px="16px"
          pb="calc(12px + env(safe-area-inset-bottom))"
          pt="12px"
        >
          <Button
            display="flex"
            w="100%"
            maxW="440px"
            mx="auto"
            minH="44px"
            size="lg"
            colorPalette="brand"
            css={{ borderRadius: CARD_RADIUS }}
            disabled={!choice}
            onClick={handleContinue}
            data-testid="choice-continue"
          >
            Continuar
          </Button>
        </Box>
      }
    >
      <Stack gap="24px">
        <Stack gap="8px">
          <Text
            as="h1"
            fontSize="2xl"
            fontWeight="bold"
            lineHeight="tight"
            textWrap="balance"
          >
            Tu cuenta
          </Text>
          <Text as="p" fontSize="md" color="fg.muted">
            ¿Qué tipo de cliente sos?
          </Text>
        </Stack>
        <RadioCard.Root
          orientation="vertical"
          colorPalette="brand"
          value={choice ?? ""}
          onValueChange={(details) => setChoice(details.value as AccountChoice)}
          gap="10px"
          w="100%"
        >
          {OPTIONS.map((option) => {
            const selected = choice === option.value;
            return (
              <RadioCard.Item
                key={option.value}
                value={option.value}
                w="100%"
                css={{ borderWidth: "0", boxShadow: "none" }}
              >
                <RadioCard.ItemHiddenInput />
                <RadioCard.ItemControl
                  w="100%"
                  flexDirection="row"
                  px="16px"
                  py="14px"
                  gap="12px"
                  alignItems="center"
                  borderWidth="1px"
                  borderColor={selected ? "brand.solid" : "border.muted"}
                  bg={selected ? "bg.panel" : "bg.subtle"}
                  transition="border-color 150ms ease-out, background-color 150ms ease-out"
                  _hover={{
                    borderColor: selected ? "brand.solid" : "border.emphasized",
                  }}
                  _focusVisible={{
                    outline: "2px solid",
                    outlineColor: "brand.focusRing",
                    outlineOffset: "2px",
                  }}
                  _motionReduce={{ transition: "none" }}
                  css={{ borderRadius: CARD_RADIUS }}
                >
                  <ChoiceRadioDot selected={selected} />
                  <RadioCard.ItemContent w="100%">
                    <RadioCard.ItemText
                      fontSize="17px"
                      fontWeight={selected ? "semibold" : "medium"}
                      color="fg"
                      transition="color 150ms ease-out"
                      _motionReduce={{ transition: "none" }}
                    >
                      {option.label}
                    </RadioCard.ItemText>
                    <RadioCard.ItemDescription
                      fontSize="0.875rem"
                      lineHeight="1.45"
                      color="fg.muted"
                      textWrap="pretty"
                    >
                      {option.description}
                    </RadioCard.ItemDescription>
                  </RadioCard.ItemContent>
                </RadioCard.ItemControl>
              </RadioCard.Item>
            );
          })}
        </RadioCard.Root>
      </Stack>
    </OnboardingShell>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/onboarding/choice")({
  errorComponent: RouteErrorFallback,
  component: OnboardingChoicePage,
});
