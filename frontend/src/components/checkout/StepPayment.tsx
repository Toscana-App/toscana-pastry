"use client";


import {
  Alert,
  Box,
  Button,
  Flex,
  RadioGroup,
  Skeleton,
  Stack,
  Text,
} from "@chakra-ui/react";
import type { PaymentMethodsState } from "@/modules/payments/hooks/usePaymentMethods";
import { PaymentMethod } from "@/types/orders";
import { TransferDetailsCard } from "@/modules/payments/components/TransferDetailsCard";

const METHOD_ORDER: readonly PaymentMethod[] = ["mercadopago", "cash", "transfer"];

/** Methods offered when the list could not be loaded: transfer needs its data. */
const FALLBACK_METHODS: readonly PaymentMethod[] = ["mercadopago", "cash"];

const METHOD_COPY: Record<PaymentMethod, { title: string; description: string }> = {
  mercadopago: {
    title: "Mercado Pago",
    description:
      "Pago online: tarjeta, transferencia o saldo. Redirigimos a la pasarela segura.",
  },
  cash: {
    title: "Efectivo",
    description: "Pagás en efectivo en la entrega (o en el retiro).",
  },
  transfer: {
    title: "Transferencia",
    description:
      "Transferencia bancaria. Te mostramos los datos acá y en Mis pedidos.",
  },
};

/** Methods the customer can pick in the current state of the list. */
export function offeredMethods(state: PaymentMethodsState): PaymentMethod[] {
  if (state.kind === "loading") return [];
  const available = state.kind === "ready" ? state.data.methods : FALLBACK_METHODS;
  return METHOD_ORDER.filter((method) => available.includes(method));
}

export function StepPayment({
  value,
  onChange,
  onNext,
  onBack,
  methods,
  onRetryMethods,
  amount,
}: {
  value: PaymentMethod;
  onChange: (method: PaymentMethod) => void;
  onNext: () => void;
  onBack: () => void;
  methods: PaymentMethodsState;
  onRetryMethods: () => void;
  /** Cart total from the server, shown as the amount to transfer. */
  amount: string;
}) {
  const offered = offeredMethods(methods);
  const canContinue = offered.includes(value);
  const account = methods.kind === "ready" ? methods.data.transfer_account : null;

  return (
    <Stack gap={4} maxW="md">
      {methods.kind === "loading" ? (
        <Stack gap={2} aria-busy="true" aria-label="Cargando medios de pago">
          {METHOD_ORDER.map((method) => (
            <Skeleton key={method} h="72px" rounded="md" />
          ))}
        </Stack>
      ) : (
        <RadioGroup.Root
          value={canContinue ? value : null}
          onValueChange={(details) =>
            onChange(String(details.value) as PaymentMethod)
          }
          aria-label="Medio de pago"
        >
          <Stack gap={2} width="100%">
            {offered.map((method) => (
              <RadioGroup.Item key={method} value={method}>
                <RadioGroup.ItemHiddenInput />
                <RadioGroup.ItemControl />
                <RadioGroup.ItemText as="div" width="100%">
                  <Box
                    borderWidth="1px"
                    borderColor="border.muted"
                    rounded="md"
                    p={3}
                    cursor="pointer"
                  >
                    <Text fontWeight="semibold">{METHOD_COPY[method].title}</Text>
                    <Text fontSize="sm" color="fg.muted">
                      {METHOD_COPY[method].description}
                    </Text>
                  </Box>
                </RadioGroup.ItemText>
              </RadioGroup.Item>
            ))}
          </Stack>
        </RadioGroup.Root>
      )}

      {methods.kind === "error" && (
        <Alert.Root status="error">
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>
              No pudimos cargar los datos para transferir.
            </Alert.Description>
          </Alert.Content>
          <Button
            variant="outline"
            size="sm"
            minH="44px"
            alignSelf="center"
            onClick={onRetryMethods}
          >
            Reintentar
          </Button>
        </Alert.Root>
      )}

      {value === "transfer" && account && (
        <TransferDetailsCard account={account} amount={amount} headingAs="h3" />
      )}

      <Flex justify="space-between" gap={3}>
        <Button variant="outline" onClick={onBack}>
          Volver
        </Button>
        <Button colorPalette="brand" onClick={onNext} disabled={!canContinue}>
          Continuar
        </Button>
      </Flex>
    </Stack>
  );
}
