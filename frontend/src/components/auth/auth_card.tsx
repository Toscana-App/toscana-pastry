import type { ReactNode } from "react";
import { Box, Container, Stack } from "@chakra-ui/react";

import { BrandLogo } from "@/components/layout/BrandLogo";

export function AuthPage({ children }: { children: ReactNode }) {
  return (
    <Container
      maxW="2xl"
      py={{ base: 6, md: 10 }}
      display="flex"
      alignItems="center"
      justifyContent="center"
      minH="100dvh"
    >
      {children}
    </Container>
  );
}

export function AuthCard({
  children,
  testId,
}: {
  children: ReactNode;
  testId?: string;
}) {
  return (
    <Box
      width="full"
      maxW="400px"
      p={{ base: 4, sm: 6, md: 8 }}
      borderRadius="lg"
      borderWidth="1px"
      borderColor="border"
      bg="bg.panel"
      data-testid={testId}
    >
      <Stack gap={6} align="center" width="full">
        <BrandLogo variant="horizontal" height={40} priority />
        {children}
      </Stack>
    </Box>
  );
}
