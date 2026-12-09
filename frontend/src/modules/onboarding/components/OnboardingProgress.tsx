import { Box, HStack } from "@chakra-ui/react";

interface OnboardingProgressProps {
  step: number;
  total: number;
}

export function OnboardingProgress({ step, total }: OnboardingProgressProps) {
  return (
    <HStack data-testid="onboarding-progress" aria-hidden="true" gap="6px">
      {Array.from({ length: total }, (_, index) => {
        const filled = index < step;
        return (
          <Box
            key={index}
            data-testid="progress-segment"
            data-filled={filled ? "true" : "false"}
            w="24px"
            h="6px"
            borderRadius="full"
            bg={filled ? "brand.solid" : "bg.emphasized"}
          />
        );
      })}
    </HStack>
  );
}
