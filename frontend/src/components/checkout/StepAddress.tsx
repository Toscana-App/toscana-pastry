"use client";


import { zodResolver } from "@hookform/resolvers/zod";
import {
  Box,
  Button,
  Field,
  Flex,
  Input,
  RadioGroup,
  Stack,
  Text,
} from "@chakra-ui/react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { toaster } from "@/lib/toaster";
import { createMyAddress } from "@/services/ordersService";
import { Address, addressToLine } from "@/types/orders";
import { AddressSelection } from "./checkoutTypes";

const newAddressSchema = z.object({
  street_line_1: z.string().min(1, "La calle es obligatoria"),
  street_line_2: z.string().optional().or(z.literal("")),
  city: z.string().optional().or(z.literal("")),
  postal_code: z.string().optional().or(z.literal("")),
  province: z.string().optional().or(z.literal("")),
  phone: z.string().optional().or(z.literal("")),
});

type NewAddressForm = z.infer<typeof newAddressSchema>;

/** The address picked before, else the default one, else the first saved. */
function initialSelection(
  addresses: Address[],
  initial: AddressSelection | null,
): string | "new" | null {
  const previous = initial?.addressId;
  if (previous && addresses.some((a) => a.id === previous)) return previous;
  if (addresses.length === 0) return "new";
  return (addresses.find((a) => a.is_default) ?? addresses[0]).id;
}

export function StepAddress({
  addresses,
  initial,
  onNext,
  onBack,
  onAddressCreated,
}: {
  addresses: Address[];
  initial: AddressSelection | null;
  onNext: (data: AddressSelection) => void;
  onBack: () => void;
  /** A saved new address joins the list, so it stays picked on the way back. */
  onAddressCreated: (address: Address) => void;
}) {
  const [selectedId, setSelectedId] = useState<string | "new" | null>(() =>
    initialSelection(addresses, initial),
  );
  const [showNewForm, setShowNewForm] = useState(
    selectedId === "new" || addresses.length === 0
  );
  const [saving, setSaving] = useState(false);

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<NewAddressForm>({
    resolver: zodResolver(newAddressSchema),
    defaultValues: {
      street_line_1: "",
      street_line_2: "",
      city: "",
      postal_code: "",
      province: "",
      phone: "",
    },
  });

  const handleSaveNew = handleSubmit(async (data) => {
    setSaving(true);
    try {
      const { address } = await createMyAddress({
        street_line_1: data.street_line_1,
        street_line_2: data.street_line_2 || null,
        city: data.city || null,
        postal_code: data.postal_code || null,
        province: data.province || null,
        phone: data.phone || null,
      });
      onAddressCreated(address);
      onNext({ addressId: address.id, line: addressToLine(address) });
    } catch (error) {
      toaster.create({
        title: "No se pudo guardar la dirección",
        description:
          error instanceof Error ? error.message : "Intentá de nuevo",
        type: "error",
      });
    } finally {
      setSaving(false);
    }
  });

  // Picking an address only selects it (WCAG 3.2.2): "Continuar" moves on.
  const continueWithSaved = () => {
    const address = addresses.find((a) => a.id === selectedId);
    if (address) onNext({ addressId: address.id, line: addressToLine(address) });
  };

  return (
    <Stack gap={4} maxW="md">
      {addresses.length > 0 ? (
        <RadioGroup.Root
          value={selectedId}
          onValueChange={(details) => {
            if (details.value === null) return;
            const id = String(details.value);
            setSelectedId(id);
            setShowNewForm(id === "new");
          }}
          disabled={saving}
        >
          <Stack gap={2} width="100%">
            {addresses.map((address) => (
              <Box
                key={address.id}
                borderWidth="1px"
                borderColor="border.muted"
                rounded="md"
                p={3}
              >
                <RadioGroup.Item value={address.id}>
                  <RadioGroup.ItemHiddenInput />
                  <RadioGroup.ItemControl />
                  <RadioGroup.ItemText as="div" width="100%">
                    <Flex
                      align="center"
                      justify="space-between"
                      gap={2}
                    >
                      <Text fontSize="sm" minW={0} overflowWrap="anywhere">{addressToLine(address)}</Text>
                      {address.is_default && (
                        <Text fontSize="xs" color="brand.fg">
                          Principal
                        </Text>
                      )}
                    </Flex>
                  </RadioGroup.ItemText>
                </RadioGroup.Item>
              </Box>
            ))}

            <RadioGroup.Item value="new">
              <RadioGroup.ItemHiddenInput />
              <RadioGroup.ItemControl />
              <RadioGroup.ItemText as="div" width="100%">
                <Text fontSize="sm" fontWeight="semibold">
                  Usar una nueva dirección
                </Text>
              </RadioGroup.ItemText>
            </RadioGroup.Item>
          </Stack>
        </RadioGroup.Root>
      ) : (
        <Text color="fg.muted" fontSize="sm">
          Todavía no tenés direcciones guardadas.
        </Text>
      )}

      {showNewForm && (
        <Box
          borderWidth="1px"
          borderColor="border.muted"
          rounded="md"
          p={4}
        >
          <Stack gap={3}>
            <Field.Root invalid={!!errors.street_line_1}>
              <Field.Label>Calle y número *</Field.Label>
              <Input
                autoComplete="address-line1"
                placeholder="Av. Siempreviva 742…"
                aria-describedby={
                  errors.street_line_1 ? "addr-street1-error" : undefined
                }
                {...register("street_line_1")}
              />
              <Field.ErrorText id="addr-street1-error">
                {errors.street_line_1?.message}
              </Field.ErrorText>
            </Field.Root>

            <Field.Root>
              <Field.Label>Piso / departamento</Field.Label>
              <Input autoComplete="address-line2" placeholder="Opcional…" {...register("street_line_2")} />
            </Field.Root>

            <Flex gap={3} wrap="wrap">
              <Field.Root>
                <Field.Label>Ciudad</Field.Label>
                <Input autoComplete="address-level2" placeholder="Opcional…" {...register("city")} />
              </Field.Root>
              <Field.Root>
                <Field.Label>Código postal</Field.Label>
                <Input autoComplete="postal-code" placeholder="Opcional…" {...register("postal_code")} />
              </Field.Root>
              <Field.Root>
                <Field.Label>Provincia</Field.Label>
                <Input autoComplete="address-level1" placeholder="Opcional…" {...register("province")} />
              </Field.Root>
            </Flex>

            <Field.Root>
              <Field.Label>Teléfono de contacto</Field.Label>
              <Input type="tel" inputMode="tel" autoComplete="tel" placeholder="Opcional…" {...register("phone")} />
            </Field.Root>

          </Stack>
        </Box>
      )}

      <Flex justify="space-between" gap={3}>
        <Button
          variant="outline"
          size={{ base: "lg", md: "md" }}
          onClick={onBack}
          disabled={saving}
        >
          Volver
        </Button>
        {showNewForm ? (
          <Button
            colorPalette="brand"
            size={{ base: "lg", md: "md" }}
            loading={saving}
            onClick={handleSaveNew}
          >
            Guardar y continuar
          </Button>
        ) : (
          <Button
            colorPalette="brand"
            size={{ base: "lg", md: "md" }}
            onClick={continueWithSaved}
          >
            Continuar
          </Button>
        )}
      </Flex>
    </Stack>
  );
}
