"use client";

import { Alert, Button, Checkbox, Fieldset, Stack, Text } from "@chakra-ui/react";
import { useState } from "react";
import { ALLERGENS, type Allergen } from "@/modules/allergens/allergens";

/**
 * The five allergens of a product (US-RES-01 S9). Saving marks the product
 * as reviewed, so the store filter starts showing it.
 */
export function AllergensEditor({
  initial,
  reviewed,
  onSave,
}: {
  initial: readonly Allergen[];
  reviewed: boolean;
  onSave: (allergens: Allergen[]) => Promise<void>;
}) {
  const [selected, setSelected] = useState<Allergen[]>(() => [...initial]);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);

  const toggle = (allergen: Allergen, checked: boolean) => {
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(allergen);
      else next.delete(allergen);
      return ALLERGENS.map((a) => a.value).filter((v) => next.has(v));
    });
  };

  const save = async () => {
    setSaving(true);
    setFailed(false);
    try {
      await onSave(selected);
    } catch {
      setFailed(true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Stack gap={4} maxW="md">
      {!reviewed ? (
        <Alert.Root status="warning">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>
              Ingredientes sin revisar: mientras tanto, el producto no aparece
              cuando el cliente usa el filtro "Ocultar los que contienen".
            </Alert.Description>
          </Alert.Content>
        </Alert.Root>
      ) : null}
      <Fieldset.Root>
        <Fieldset.Legend>Qué contiene</Fieldset.Legend>
        <Stack gap={2} mt={2}>
          {ALLERGENS.map((allergen) => (
            <Checkbox.Root
              key={allergen.value}
              checked={selected.includes(allergen.value)}
              disabled={saving}
              onCheckedChange={(details) => toggle(allergen.value, details.checked === true)}
              minH="44px"
            >
              <Checkbox.HiddenInput />
              <Checkbox.Control />
              <Checkbox.Label>{allergen.label}</Checkbox.Label>
            </Checkbox.Root>
          ))}
        </Stack>
      </Fieldset.Root>
      {failed ? (
        <Text fontSize="sm" color="fg.error" role="alert">
          No se pudieron guardar los cambios. Intentá de nuevo.
        </Text>
      ) : null}
      <Button colorPalette="brand" alignSelf="flex-start" loading={saving} onClick={() => void save()}>
        Guardar
      </Button>
    </Stack>
  );
}
