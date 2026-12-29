
import { Link as NextLink } from "@/router/navigation";
import { Button, Container, Flex, Heading, Text } from "@chakra-ui/react";

function UnauthorizedPage() {
  return (
    <Container maxW="2xl" minH="100dvh">
      <Flex direction="column" align="center" justify="center" gap={4} minH="100dvh">
        <Heading as="h1" fontSize="3xl" textWrap="balance">Acceso denegado</Heading>
        <Text color="fg.muted" textAlign="center">
          Tu cuenta no tiene permisos para ver esta página.
        </Text>
        <Flex gap={3}>
          <Button colorPalette="brand" asChild>
            <NextLink href="/">Ir a inicio</NextLink>
          </Button>
          <Button variant="outline" asChild>
            <NextLink href="/login">Ingresar con otra cuenta</NextLink>
          </Button>
        </Flex>
      </Flex>
    </Container>
  );
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/unauthorized")({
  errorComponent: RouteErrorFallback,
  component: UnauthorizedPage,
});
