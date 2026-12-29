import { Box, Button, Container, Heading, Text } from "@chakra-ui/react";
import { useRouter } from "@tanstack/react-router";

export function RouteErrorFallback({ error, reset }: { error: unknown; reset: () => void }) {
  const router = useRouter();
  return (
    <Container maxW="2xl" py={16}>
      <Box textAlign="center">
        <Heading as="h1" size="2xl" mb={4}>
          Algo salió mal
        </Heading>
        <Text color="fg.muted" mb={6}>
          {error instanceof Error ? error.message : "Ocurrió un error inesperado."}
        </Text>
        <Box display="flex" gap={3} justifyContent="center">
          <Button colorPalette="brand" onClick={reset}>
            Reintentar
          </Button>
          <Button variant="outline" onClick={() => router.navigate({ to: "/" })}>
            Ir a inicio
          </Button>
        </Box>
      </Box>
    </Container>
  );
}

export function RoutePendingFallback() {
  return (
    <Container maxW="4xl" py={10}>
      <Text color="fg.muted">Cargando…</Text>
    </Container>
  );
}
