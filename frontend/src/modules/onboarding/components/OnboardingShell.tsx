import type { ReactNode } from "react";
import { Box } from "@chakra-ui/react";

interface OnboardingShellProps {
  header?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
}

export function OnboardingShell({ header, footer, children }: OnboardingShellProps) {
  return (
    <Box minH="calc(100dvh - 4.3125rem)" bg="bg" display="flex" flexDirection="column">
      {header}
      <Box
        as="main"
        flex="1"
        display="flex"
        justifyContent="center"
        alignItems="flex-start"
        w="100%"
        px="16px"
        pt="24px"
        pb="24px"
      >
        <Box w="100%" maxW="440px">
          {children}
        </Box>
      </Box>
      {footer}
    </Box>
  );
}
