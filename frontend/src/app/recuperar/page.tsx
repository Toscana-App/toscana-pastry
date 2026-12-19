import { headers } from "next/headers";
import { Suspense } from "react";
import {
  Box,
  Container,
  Heading,
  Stack,
  Text,
  VStack,
} from "@chakra-ui/react";

import RecuperarContent from "@/components/auth/RecuperarContent";
import { BrandLogo } from "@/components/layout/BrandLogo";

function RecuperarPlaceholder() {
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
          Recuperar contraseña
        </Heading>
        <Text color="fg.muted" textAlign="center">
          Ingresá el email de tu cuenta.
        </Text>
      </Stack>
    </Box>
  );
}

export const metadata = {
  title: "Recuperar contraseña · Pastelería Toscana",
};

export default function RecuperarPage() {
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
        <Suspense fallback={<RecuperarPlaceholder />}>
          <RecuperarContent />
        </Suspense>
      </VStack>
    </Container>
  );
}
