import { Box, Button } from "@chakra-ui/react";
import { ArrowRightIcon } from "../icons";

interface OnboardingFooterProps {
  label?: string;
  onSkip: () => void;
}

export function OnboardingFooter({
  label = "Configurar más tarde",
  onSkip,
}: OnboardingFooterProps) {
  return (
    <Box
      as="footer"
      borderTop="1px"
      borderColor="border"
      w="100%"
      px="16px"
      py="12px"
      display="flex"
      justifyContent="center"
    >
      <Button
        variant="ghost"
        color="fg.muted"
        minH="44px"
        onClick={onSkip}
        className="group"
        data-testid="onboarding-skip"
      >
        {label}
        <ArrowRightIcon
          boxSize="15px"
          ms="6px"
          aria-hidden="true"
          transition="transform 200ms ease-out"
          _groupHover={{ transform: "translateX(2px)" }}
          _motionReduce={{ transition: "none" }}
        />
      </Button>
    </Box>
  );
}
