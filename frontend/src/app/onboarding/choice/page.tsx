"use client";

import { useRouter } from "next/navigation";
import { SimpleGrid, Stack, Text } from "@chakra-ui/react";
import { OnboardingHeader, OnboardingShell, OptionCard } from "@/modules/onboarding";
import {
  BUSINESS_ONBOARDING_HREF,
  PERSONAL_ONBOARDING_HREF,
} from "@/lib/portalRoutes";

export default function OnboardingChoicePage() {
  const router = useRouter();

  return (
    <OnboardingShell header={<OnboardingHeader step={1} total={1} />}>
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
            Elegí cómo querés usar la plataforma.
          </Text>
        </Stack>
        <SimpleGrid
          role="radiogroup"
          aria-label="Tipo de cuenta"
          columns={{ base: 1, sm: 2 }}
          gap="10px"
          w="100%"
        >
          <OptionCard
            selected={false}
            onSelect={() => router.push(PERSONAL_ONBOARDING_HREF)}
          >
            <Stack gap="2px">
              <Text fontWeight="semibold">Quiero comprar</Text>
              <Text fontSize="sm" color="fg.muted">
                Accedé a los pedidos y precios de consumidor
              </Text>
            </Stack>
          </OptionCard>
          <OptionCard
            selected={false}
            onSelect={() => router.push(BUSINESS_ONBOARDING_HREF)}
          >
            <Stack gap="2px">
              <Text fontWeight="semibold">Quiero vender</Text>
              <Text fontSize="sm" color="fg.muted">
                Vendé en la plataforma y pedí como revendedor
              </Text>
            </Stack>
          </OptionCard>
        </SimpleGrid>
      </Stack>
    </OnboardingShell>
  );
}