import { headers } from "next/headers";
import { Suspense } from "react";
import { Box, Container, Heading, Separator, Stack, Text, VStack } from "@chakra-ui/react";

import RegistrationForm from "@/components/auth/RegistrationForm";
import { BrandLogo } from "@/components/layout/BrandLogo";

function RegistrationFormPlaceholder() {
  return (
    <Box
      width="100%"
      maxW="400px"
      p={8}
      borderRadius="lg"
      borderWidth="1px"
      borderColor="border"
      boxShadow="lg"
      bg="bg.panel"
    >
      <Stack gap={6} align="center">
        <Heading as="h1" fontSize="2xl">
          Crear cuenta
        </Heading>
        <Text color="fg.muted" textAlign="center">
          Registrate para ver tus pedidos, presupuestos y entregas.
        </Text>
        <Separator />
      </Stack>
    </Box>
  );
}

export const metadata = {
  title: "Crear cuenta · Pastelería Toscana",
};

export default function RegistroPage() {
  headers();
  return (
    <Container
      maxW="2xl"
      py={20}
      display="flex"
      alignItems="center"
      justifyContent="center"
      minH="100dvh"
    >
      <VStack gap={8} width="full" align="center">
        <BrandLogo variant="vertical" height={150} priority />
        <Suspense fallback={<RegistrationFormPlaceholder />}>
          <RegistrationForm />
        </Suspense>
      </VStack>
    </Container>
  );
}
