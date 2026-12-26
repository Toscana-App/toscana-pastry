import { Flex, HStack, Text } from "@chakra-ui/react";
import { OnboardingProgress } from "./OnboardingProgress";

interface OnboardingHeaderProps {
  step: number;
  total: number;
}

export function OnboardingHeader({ step, total }: OnboardingHeaderProps) {
  if (total <= 1) return null;

  return (
    <Flex
      as="header"
      justify="flex-end"
      w="100%"
      maxW="472px"
      mx="auto"
      px="16px"
      pt="12px"
    >
      <HStack gap="10px">
        <OnboardingProgress step={step} total={total} />
        <Text fontSize="sm" color="fg.muted" whiteSpace="nowrap">
          Paso {step} de {total}
        </Text>
      </HStack>
    </Flex>
  );
}
