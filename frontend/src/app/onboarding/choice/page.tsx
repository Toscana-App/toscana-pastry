"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Box, Button, RadioCard, Stack, Text } from "@chakra-ui/react";
import { OnboardingHeader, OnboardingShell } from "@/modules/onboarding";
import {
  BUSINESS_ONBOARDING_HREF,
  PERSONAL_ONBOARDING_HREF,
} from "@/lib/portalRoutes";

type AccountChoice = "personal" | "business";

const OPTIONS: { value: AccountChoice; label: string }[] = [
  { value: "personal", label: "Consumidor Final" },
  { value: "business", label: "Comercio" },
];

export default function OnboardingChoicePage() {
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
          borderTop="1px"
          borderColor="border"
          px="16px"
          pb="calc(12px + env(safe-area-inset-bottom))"
          pt="12px"
        >
          <Button
            w="100%"
            minH="44px"
            size="lg"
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
            as="p"
            fontSize="0.875rem"
            fontWeight="bold"
            textTransform="uppercase"
            letterSpacing="0.12em"
            color="brand.fg"
          >
            Onboarding
          </Text>
          <Text
            as="h1"
            fontSize={{ base: "24px", sm: "28px" }}
            fontWeight="bold"
            lineHeight="tight"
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
          size="lg"
          value={choice ?? ""}
          onValueChange={(details) => setChoice(details.value as AccountChoice)}
          gap="10px"
          w="100%"
        >
          {OPTIONS.map((option) => (
            <RadioCard.Item key={option.value} value={option.value} w="100%">
              <RadioCard.ItemHiddenInput />
              <RadioCard.ItemControl minH="56px" px="16px">
                <RadioCard.ItemText fontWeight="semibold">
                  {option.label}
                </RadioCard.ItemText>
                <RadioCard.ItemIndicator />
              </RadioCard.ItemControl>
            </RadioCard.Item>
          ))}
        </RadioCard.Root>
      </Stack>
    </OnboardingShell>
  );
}
