"use client";


import {
  Box,
  Button,
  Field,
  Flex,
  Input,
  RadioCard,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
} from "@chakra-ui/react";
import { useId, useRef, useState } from "react";
import { pickupSentence } from "@/modules/storefront/service";
import type { StorefrontState } from "@/modules/storefront/hooks/useStorefront";
import { DELIVERY_MODE_LABELS, DeliveryMode } from "@/types/orders";
import { DeliveryData } from "./checkoutTypes";

const MIN_LEAD_DAYS = 2;
const MAX_LEAD_DAYS = 90;

// Local calendar date as YYYY-MM-DD. toISOString() would give the UTC date,
// which in Argentina is already tomorrow from 21:00.
function todayPlus(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${month}-${day}`;
}

const PICKUP_ERROR = "No pudimos cargar la dirección de retiro.";

function PickupDescription({ storefront }: { storefront: StorefrontState }) {
  if (storefront.kind === "loading") {
    return <Skeleton as="span" display="block" h="1.25em" w="80%" />;
  }
  // The error and its retry show once, under the options.
  if (storefront.kind === "error") return <>Retirás en el local.</>;
  return <>{pickupSentence(storefront.info)}</>;
}

export function StepDelivery({
  data,
  storefront,
  onChange,
  onNext,
  onBack,
}: {
  data: DeliveryData;
  storefront: StorefrontState;
  onChange: (data: DeliveryData) => void;
  onNext: () => void;
  onBack: () => void;
}) {
  const [showErrors, setShowErrors] = useState(false);
  const groupRef = useRef<HTMLDivElement>(null);
  const dateRef = useRef<HTMLInputElement>(null);
  const modeLabelId = useId();
  const modeErrorId = useId();

  const minDate = todayPlus(MIN_LEAD_DAYS);
  const maxDate = todayPlus(MAX_LEAD_DAYS);
  const mode = data.delivery_mode;
  const dateInvalid = data.date === "" || data.date < minDate || data.date > maxDate;
  const modeMissing = mode === null;

  // "Continuar" is never disabled: it says what is missing and moves focus there.
  const next = () => {
    if (modeMissing || dateInvalid) {
      setShowErrors(true);
      if (modeMissing) {
        groupRef.current?.querySelector<HTMLInputElement>("input")?.focus();
      } else {
        dateRef.current?.focus();
      }
      return;
    }
    onNext();
  };

  return (
    <Stack gap={5} maxW="2xl">
      <Box ref={groupRef}>
        <Text id={modeLabelId} fontWeight="semibold" mb={3}>
          ¿Cómo recibís tu pedido?
        </Text>
        <RadioCard.Root
          colorPalette="brand"
          orientation="vertical"
          align="start"
          value={mode ?? ""}
          invalid={showErrors && modeMissing}
          aria-labelledby={modeLabelId}
          aria-describedby={showErrors && modeMissing ? modeErrorId : undefined}
          onValueChange={(details) =>
            onChange({ ...data, delivery_mode: details.value as DeliveryMode })
          }
        >
          <SimpleGrid columns={{ base: 1, md: 2 }} gap={3}>
            <RadioCard.Item value="delivery">
              <RadioCard.ItemHiddenInput />
              <RadioCard.ItemControl minH="48px">
                <RadioCard.ItemContent>
                  <RadioCard.ItemText>{DELIVERY_MODE_LABELS.delivery}</RadioCard.ItemText>
                  <RadioCard.ItemDescription>
                    Elegís la dirección en el paso siguiente.
                  </RadioCard.ItemDescription>
                </RadioCard.ItemContent>
                <RadioCard.ItemIndicator />
              </RadioCard.ItemControl>
            </RadioCard.Item>
            <RadioCard.Item value="pickup">
              <RadioCard.ItemHiddenInput />
              <RadioCard.ItemControl minH="48px">
                <RadioCard.ItemContent>
                  <RadioCard.ItemText>{DELIVERY_MODE_LABELS.pickup}</RadioCard.ItemText>
                  <RadioCard.ItemDescription>
                    <PickupDescription storefront={storefront} />
                  </RadioCard.ItemDescription>
                </RadioCard.ItemContent>
                <RadioCard.ItemIndicator />
              </RadioCard.ItemControl>
            </RadioCard.Item>
          </SimpleGrid>
        </RadioCard.Root>
        {storefront.kind === "error" ? (
          <Flex mt={2} gap={3} align="center" wrap="wrap" role="status">
            <Text fontSize="sm" color="fg.muted">
              {PICKUP_ERROR}
            </Text>
            <Button variant="outline" size="sm" minH="44px" onClick={storefront.retry}>
              Reintentar
            </Button>
          </Flex>
        ) : null}
        {showErrors && modeMissing ? (
          <Text id={modeErrorId} fontSize="sm" color="fg.error" mt={2}>
            Elegí cómo recibís tu pedido.
          </Text>
        ) : null}
      </Box>

      <Field.Root invalid={showErrors && dateInvalid} maxW="md">
        <Field.Label>
          {mode === "pickup" ? "Fecha de retiro" : "Fecha de entrega"}
        </Field.Label>
        <Input
          ref={dateRef}
          type="date"
          name="delivery_date"
          autoComplete="off"
          value={data.date}
          min={minDate}
          max={maxDate}
          onChange={(e) => onChange({ ...data, date: e.target.value })}
        />
        {showErrors && dateInvalid ? (
          <Field.ErrorText>
            Elegí una fecha con al menos {MIN_LEAD_DAYS} días de anticipación.
          </Field.ErrorText>
        ) : (
          <Field.HelperText>
            Mínimo {MIN_LEAD_DAYS} días de anticipación.
          </Field.HelperText>
        )}
      </Field.Root>

      <Flex justify="space-between" gap={3} maxW="md">
        <Button variant="outline" size={{ base: "lg", md: "md" }} onClick={onBack}>
          Volver
        </Button>
        <Button colorPalette="brand" size={{ base: "lg", md: "md" }} onClick={next}>
          Continuar
        </Button>
      </Flex>
    </Stack>
  );
}
