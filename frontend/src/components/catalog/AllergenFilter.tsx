"use client";

import { CheckboxCard, Fieldset, Flex } from "@chakra-ui/react";
import { ALLERGENS, type Allergen } from "@/modules/allergens/allergens";

/**
 * "Ocultar los que contienen": five chips that hide the products containing
 * an allergen. An exclusion filter on purpose: it never promises absence.
 */
export function AllergenFilter({
  value,
  onChange,
}: {
  value: readonly Allergen[];
  onChange: (next: Allergen[]) => void;
}) {
  const toggle = (allergen: Allergen, checked: boolean) => {
    const next = new Set(value);
    if (checked) next.add(allergen);
    else next.delete(allergen);
    onChange(ALLERGENS.map((a) => a.value).filter((v) => next.has(v)));
  };

  return (
    <Fieldset.Root>
      <Fieldset.Legend fontSize="sm" fontWeight="semibold" color="fg" mb={2}>
        Ocultar los que contienen
      </Fieldset.Legend>
      <Flex gap={2} wrap="wrap">
        {ALLERGENS.map((allergen) => {
          const checked = value.includes(allergen.value);
          return (
            <CheckboxCard.Root
              key={allergen.value}
              size="sm"
              colorPalette="brand"
              checked={checked}
              onCheckedChange={(details) => toggle(allergen.value, details.checked === true)}
              w="auto"
              flex="0 0 auto"
            >
              <CheckboxCard.HiddenInput />
              <CheckboxCard.Control
                minH="44px"
                px={4}
                py={0}
                rounded="full"
                alignItems="center"
                bg={checked ? "brand.muted" : "bg.panel"}
                borderColor={checked ? "brand.solid" : "border"}
              >
                <CheckboxCard.Indicator />
                <CheckboxCard.Label fontSize="sm" fontWeight={checked ? "semibold" : "normal"}>
                  {allergen.label}
                </CheckboxCard.Label>
              </CheckboxCard.Control>
            </CheckboxCard.Root>
          );
        })}
      </Flex>
    </Fieldset.Root>
  );
}
