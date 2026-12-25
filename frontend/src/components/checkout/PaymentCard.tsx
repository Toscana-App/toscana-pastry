"use client";


import { Alert, Box, Button, Flex, Stack, Text } from "@chakra-ui/react";
import { ShimmerDot } from "@/components/ui/skeleton";

import { useCallback, useEffect, useState } from "react";
import {
  fetchOrderPaymentStatus,
  initOrderPayment,
} from "@/services/ordersService";
import { OrderDetail } from "@/types/orders";

const POLL_INTERVAL_MS = 5000;
const MAX_POLLS = 12;

type PollState =
  | { kind: "idle" }
  | { kind: "pending" }
  | { kind: "approved" }
  | { kind: "rejected"; reason: string }
  | { kind: "error"; message: string };

const REJECTION_REASONS: Record<string, string> = {
  rejected: "El pago fue rechazado por el emisor.",
  failed: "El pago falló. Intentá de nuevo o pagá en efectivo.",
};

// Exact hosts Mercado Pago uses for Argentina's checkout `init_point`
// (production) and `sandbox_init_point` (TEST- credentials). Subdomains are
// not trusted by suffix: every host must be listed here.
const ALLOWED_CHECKOUT_HOSTS: ReadonlySet<string> = new Set([
  "www.mercadopago.com.ar",
  "sandbox.mercadopago.com.ar",
]);

/**
 * Returns the checkout URL unchanged when it is an https link to an allowed
 * Mercado Pago host with no credentials and no custom port; otherwise `null`,
 * so the payment button is not rendered.
 */
export function toTrustedCheckoutUrl(raw: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(raw);
  } catch {
    return null;
  }
  if (parsed.protocol !== "https:") return null;
  if (parsed.username !== "" || parsed.password !== "") return null;
  if (parsed.port !== "") return null;
  if (!ALLOWED_CHECKOUT_HOSTS.has(parsed.hostname)) return null;
  return parsed.href;
}

function makeIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export function PaymentCard({ order }: { order: OrderDetail }) {
  const isMercadopago = order.payment_method === "mercadopago";
  const [attempt, setAttempt] = useState(isMercadopago ? 1 : 0);
  const [state, setState] = useState<PollState>({ kind: "idle" });
  const [reference, setReference] = useState<string | null>(null);
  const [checkoutHref, setCheckoutHref] = useState<string | null>(null);

  useEffect(() => {
    if (attempt === 0) return;
    let cancelled = false;
    (async () => {
      try {
        const init = await initOrderPayment(order.id, makeIdempotencyKey());
        if (cancelled) return;
        setReference(init.reference);
        setCheckoutHref(toTrustedCheckoutUrl(init.checkout_url));
      } catch (error) {
        if (!cancelled) {
          setState({
            kind: "error",
            message:
              error instanceof Error
                ? error.message
                : "No se pudo iniciar el pago.",
          });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [attempt, order.id]);

  useEffect(() => {
    if (reference === null) return;
    let pollsLeft = MAX_POLLS;
    let done = false;

    const tick = async (): Promise<void> => {
      if (done) return;
      try {
        const status = await fetchOrderPaymentStatus(order.id);
        if (done) return;
        if (status.paid || status.status === "approved") {
          done = true;
          setState({ kind: "approved" });
          return;
        }
        if (status.status === "rejected" || status.status === "failed") {
          done = true;
          setState({
            kind: "rejected",
            reason: REJECTION_REASONS[status.status] ?? "Pago no aprobado.",
          });
          return;
        }
      } catch {
      }
      if (!done) setState({ kind: "pending" });
    };

    void tick();
    const intervalId = setInterval(() => {
      if (done) {
        clearInterval(intervalId);
        return;
      }
      pollsLeft -= 1;
      if (pollsLeft <= 0) {
        clearInterval(intervalId);
        return;
      }
      void tick();
    }, POLL_INTERVAL_MS);

    return () => {
      done = true;
      clearInterval(intervalId);
    };
  }, [reference, order.id]);

  const retry = useCallback(() => {
    setState({ kind: "pending" });
    setReference(null);
    setCheckoutHref(null);
    setAttempt((a) => a + 1);
  }, []);

  if (order.payment_method === "transfer") {
    return (
      <Alert.Root status="info">
        <Alert.Indicator />
        <Alert.Content>
          <Alert.Title>Pagar por transferencia</Alert.Title>
          <Alert.Description>
            Te compartimos los datos bancarios y confirmamos tu pedido al
            recibir la transferencia.
          </Alert.Description>
        </Alert.Content>
      </Alert.Root>
    );
  }

  if (!isMercadopago) {
    return (
      <Alert.Root status="info">
        <Alert.Indicator />
        <Alert.Content>
          <Alert.Title>Pagar en efectivo en la entrega</Alert.Title>
          <Alert.Description>
            No hace falta pago online: abonás al recibir tu pedido.
          </Alert.Description>
        </Alert.Content>
      </Alert.Root>
    );
  }

  return (
    <Box borderWidth="1px" borderColor="border.muted" rounded="md" p={4}>
      <Stack gap={3} aria-live="polite">
        <Text fontWeight="semibold" translate="no">Mercado Pago</Text>

        {state.kind === "idle" && (
          <Text fontSize="sm" color="fg.muted">
            Preparamos tu pago…
          </Text>
        )}

        {state.kind === "pending" && (
          <Flex align="center" gap={3}>
            <ShimmerDot size="14px" />
            <Text fontSize="sm">
              Procesando pago, esto puede tardar unos segundos…
            </Text>
          </Flex>
        )}

        {state.kind === "approved" && (
          <Alert.Root status="success" width="100%">
            <Alert.Indicator />
            <Alert.Content>
              <Alert.Title>¡Pago aprobado!</Alert.Title>
              <Alert.Description>
                Tu pedido quedó confirmado con el pago online.
              </Alert.Description>
            </Alert.Content>
          </Alert.Root>
        )}

        {(state.kind === "rejected" || state.kind === "error") && (
          <Stack gap={3} width="100%">
            <Alert.Root status="error" width="100%">
              <Alert.Indicator />
              <Alert.Content>
                <Alert.Title>
                  {state.kind === "rejected"
                    ? "Pago no aprobado"
                    : "Error al iniciar el pago"}
                </Alert.Title>
                <Alert.Description>
                  {state.kind === "rejected" ? state.reason : state.message}
                </Alert.Description>
              </Alert.Content>
            </Alert.Root>
            <Flex justify="flex-end">
              <Button size="sm" variant="outline" onClick={retry}>
                Reintentar pago
              </Button>
            </Flex>
          </Stack>
        )}

        {reference !== null && state.kind === "pending" && (
          <Stack gap={2} width="100%">
            <Text fontSize="xs" color="fg.muted" overflowWrap="anywhere">
              Reference: {reference}
            </Text>
            {checkoutHref !== null && (
              <Button asChild size="sm" colorPalette="brand">
                <a href={checkoutHref} rel="noopener noreferrer">
                  Ir a pagar con Mercado Pago
                </a>
              </Button>
            )}
          </Stack>
        )}
      </Stack>
    </Box>
  );
}
