"use client";

import { useEffect, useState } from "react";
import { Link as NextLink } from "@/router/navigation";
import { Button, Card, Stack, Text } from "@chakra-ui/react";
import { ApiError, getTenant } from "@/lib/api";

export function TenantSetupEmptyState() {
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function checkTenant() {
      try {
        await getTenant();
      } catch (error) {
        if (cancelled) return;
        if (error instanceof ApiError && error.status === 404) {
          setMissing(true);
        }
      }
    }
    void checkTenant();
    return () => {
      cancelled = true;
    };
  }, []);

  if (!missing) return null;

  return (
    <Card.Root
      borderRadius="lg"
      borderWidth="1px"
      borderColor="border"
      bg="bg.panel"
    >
      <Card.Body>
        <Stack gap={3}>
          <Text fontWeight="bold">Configurar mi negocio</Text>
          <Text color="fg.muted" fontSize="sm">
            Todavía no registraste tu negocio. Completá el onboarding para
            personalizar tus presupuestos y tus pedidos.
          </Text>
          <Button
            asChild
            colorPalette="brand"
            alignSelf="flex-start"
            minH="44px"
            borderRadius="lg"
          >
            <NextLink href="/onboarding/tenant">Configurar mi negocio</NextLink>
          </Button>
        </Stack>
      </Card.Body>
    </Card.Root>
  );
}