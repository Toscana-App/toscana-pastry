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
            minH="48px"
            size="lg"
            borderRadius="md"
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
              <RadioCard.Item key={option.value} value={option.value} w="100%">
                <RadioCard.ItemHiddenInput />
                <RadioCard.ItemControl
                  w="100%"
                  minH="64px"
                  px="16px"
                  py="12px"
                  gap="12px"
                  alignItems="center"
                  borderRadius="md"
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
                >
                  <RadioCard.ItemText
                    fontSize="17px"
                    fontWeight={selected ? "semibold" : "medium"}
                    color={selected ? "fg" : "fg.muted"}
                    transition="color 150ms ease-out"
                    _motionReduce={{ transition: "none" }}
                  >
                    {option.label}
                  </RadioCard.ItemText>
                  <ChoiceRadioDot selected={selected} />
                </RadioCard.ItemControl>
              </RadioCard.Item>
            );
          })}
        </RadioCard.Root>
      </Stack>
    </OnboardingShell>
  );
}
