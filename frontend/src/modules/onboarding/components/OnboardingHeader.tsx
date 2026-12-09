import { Flex, HStack, Text } from "@chakra-ui/react";
import { BrandLogo } from "@/components/layout/BrandLogo";
import { OnboardingProgress } from "./OnboardingProgress";

interface OnboardingHeaderProps {
  step: number;
  total: number;
}

export function OnboardingHeader({ step, total }: OnboardingHeaderProps) {
  return (
    <Flex
      as="header"
      justify="space-between"
      align="center"
      w="100%"
      px="16px"
      py="12px"
      gap="12px"
    >
      <BrandLogo variant="horizontal" height={36} />
      <HStack gap="10px">
        <OnboardingProgress step={step} total={total} />
        <Text fontSize="sm" color="fg.muted" whiteSpace="nowrap">
          Paso {step} de {total}
        </Text>
      </HStack>
    </Flex>
  );
}
