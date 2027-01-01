"use client";

import { Box, Heading, List, Text } from "@chakra-ui/react";
import { useId } from "react";
import { ALLERGENS, type Allergen } from "@/modules/allergens/allergens";

/**
 * "Qué contiene" on the product detail, before adding to the cart (US-RES-01 S8).
 * An unreviewed product says so instead of listing what it might lack.
 */
export function AllergenSection({
  allergens,
  reviewed,
  notice,
}: {
  allergens: readonly Allergen[];
  reviewed: boolean;
  notice: string;
}) {
  const headingId = useId();
  const contained = ALLERGENS.filter((a) => allergens.includes(a.value));

  return (
    <Box as="section" aria-labelledby={headingId}>
      <Heading as="h2" size="md" id={headingId} mb={2}>
        Qué contiene
      </Heading>
      {contained.length > 0 ? (
        <List.Root ps={5} gap={1}>
          {contained.map((allergen) => (
            <List.Item key={allergen.value}>{allergen.label}</List.Item>
          ))}
        </List.Root>
      ) : null}
      {!reviewed ? (
        <Text mt={contained.length > 0 ? 2 : 0} fontWeight="medium">
          Ingredientes sin confirmar. Consultanos por WhatsApp.
        </Text>
      ) : null}
      <Text fontSize="sm" color="fg.muted" mt={2}>
        {notice}
      </Text>
    </Box>
  );
}
