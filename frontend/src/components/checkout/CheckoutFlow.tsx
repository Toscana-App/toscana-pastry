"use client";


import {
  Box,
  Button,
  Center,
  Container,
  Flex,
  Heading,
  Progress,
  Stack,
  Steps,
  Text,
} from "@chakra-ui/react";
import { CheckoutSkeleton } from "@/components/ui/skeleton";

import { useCallback, useEffect, useRef, useState } from "react";
import { Link as NextLink } from "@/router/navigation";
import { useAuth } from "@/contexts/AuthContext";
import { usePaymentMethods } from "@/modules/payments/hooks/usePaymentMethods";
import { useStorefront } from "@/modules/storefront/hooks/useStorefront";
import { trackEvent } from "@/lib/analytics";
import { cartItems, cartValue } from "@/lib/ga4-ecommerce";
import { toaster } from "@/lib/toaster";
import { fetchCart } from "@/services/cartService";
import { fetchMyAddresses } from "@/services/ordersService";
import { Address, CartResponse, OrderDetail } from "@/types/orders";
import { OrderSummaryPanel } from "./OrderSummaryPanel";
import {
  AddressSelection,
  ContactData,
  DeliveryData,
  PaymentData,
  StepId,
  stepsFor,
} from "./checkoutTypes";
import { StepAddress } from "./StepAddress";
import { StepContact } from "./StepContact";
import { StepDelivery } from "./StepDelivery";
import { StepPayment } from "./StepPayment";
import { CheckoutSuccess, StepReview } from "./StepReview";

export function CheckoutFlow() {
  const { user } = useAuth();
  // Loaded with the cart, not when the payment step opens, to avoid a waterfall.
  const paymentMethods = usePaymentMethods();
  const storefront = useStorefront();

  const [cart, setCart] = useState<CartResponse | null>(null);
  const [addresses, setAddresses] = useState<Address[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadKey, setLoadKey] = useState(0);

  const [stepId, setStepId] = useState<StepId>("contact");
  const [contact, setContact] = useState<ContactData | null>(null);
  const [address, setAddress] = useState<AddressSelection | null>(null);
  const [delivery, setDelivery] = useState<DeliveryData>({
    date: "",
    delivery_mode: null,
  });
  const [payment, setPayment] = useState<PaymentData>({
    payment_method: "cash",
  });
  const [placed, setPlaced] = useState<OrderDetail | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const [cartRes, addrRes] = await Promise.all([
          fetchCart(),
          fetchMyAddresses(),
        ]);
        if (cancelled) return;
        setCart(cartRes);
        setAddresses(addrRes.items ?? []);
      } catch (error) {
        if (cancelled) return;
        toaster.create({
          title: "No se pudo cargar el checkout",
          description:
            error instanceof Error ? error.message : "Intentá de nuevo",
          type: "error",
        });
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [loadKey]);

  // Ref: begin_checkout debe disparar una sola vez por sesión de checkout;
  // el efecto re-correría en dev (StrictMode) y re-dispararía el evento.
  const checkoutTrackedRef = useRef(false);

  useEffect(() => {
    if (!cart) return;
    if (cart.items.filter((item) => item.available !== false).length === 0) return;
    if (checkoutTrackedRef.current) return;
    checkoutTrackedRef.current = true;
    trackEvent("begin_checkout", {
      value: cartValue(cart),
      currency: "ARS",
      items: cartItems(cart),
    });
  }, [cart]);

  const retryLoad = useCallback(() => {
    setLoading(true);
    setLoadKey((k) => k + 1);
  }, []);

  const steps = stepsFor(delivery.delivery_mode);
  const stepIndex = Math.max(0, steps.findIndex((s) => s.id === stepId));
  const currentStep = steps[stepIndex];

  // Moves to the next or previous step of the current flow (pickup has no
  // address step). Date and address are kept when the mode changes back.
  const move = useCallback(
    (offset: 1 | -1) => {
      const flow = stepsFor(delivery.delivery_mode);
      const index = flow.findIndex((s) => s.id === stepId);
      const target = flow[Math.max(0, Math.min(flow.length - 1, index + offset))];
      setStepId(target.id);
    },
    [delivery.delivery_mode, stepId],
  );
  const goNext = useCallback(() => move(1), [move]);
  const goBack = useCallback(() => move(-1), [move]);

  // On a step change, focus the step title so screen readers start there.
  const stepTitleRef = useRef<HTMLHeadingElement>(null);
  const firstStepRef = useRef(true);
  useEffect(() => {
    if (firstStepRef.current) {
      firstStepRef.current = false;
      return;
    }
    stepTitleRef.current?.focus();
  }, [stepId]);

  if (loading) {
    return <CheckoutSkeleton />;
  }

  if (cart === null) {
    return (
      <Center minH="50dvh" py={12}>
        <Stack gap={4} align="center" textAlign="center" role="alert">
          <Heading as="h1" size="md">No se pudo cargar tu carrito</Heading>
          <Button variant="outline" onClick={retryLoad}>
            Reintentar
          </Button>
        </Stack>
      </Center>
    );
  }

  if (placed) {
    return (
      <Container maxW="2xl" py={10}>
        <CheckoutSuccess
          order={placed}
          storefront={storefront.kind === "ready" ? storefront.info : null}
        />
      </Container>
    );
  }

  if (cart.items.length === 0) {
    return (
      <Center minH="50dvh" py={12}>
        <Stack gap={4} align="center" textAlign="center">
          <Heading as="h1" size="lg" textWrap="balance">
            Tu carrito está vacío
          </Heading>
          <Text color="fg.muted">
            Agregá productos desde el catálogo para iniciar un pedido.
          </Text>
          <Button colorPalette="brand" size="sm" asChild>
            <NextLink href="/">Ir al catálogo</NextLink>
          </Button>
        </Stack>
      </Center>
    );
  }

  if (cart.items.every((item) => item.available === false)) {
    return (
      <Center minH="50dvh" py={12}>
        <Stack gap={4} align="center" textAlign="center">
          <Heading as="h1" size="lg" textWrap="balance">
            No hay productos disponibles
          </Heading>
          <Text color="fg.muted">
            Los productos de tu carrito quedaron sin stock o no están
            disponibles. Quitálos del carrito para continuar.
          </Text>
          <Button colorPalette="brand" size="sm" asChild>
            <NextLink href="/carrito">Ir al carrito</NextLink>
          </Button>
        </Stack>
      </Center>
    );
  }

  return (
    <Container maxW="4xl" py={8}>
      <Heading as="h1" size="lg" textWrap="balance" mb={6}>
        Finalizar pedido
      </Heading>
      <Flex gap={6} wrap="wrap" align="flex-start">
        <Box flex="1 1 420px" minW="300px">
          <Stack gap={2} hideFrom="md">
            <Text fontSize="md" fontWeight="medium">
              Paso {stepIndex + 1} de {steps.length} · {currentStep.title}
            </Text>
            <Progress.Root
              value={((stepIndex + 1) / steps.length) * 100}
              size="xs"
              colorPalette="brand"
              aria-label={`Paso ${stepIndex + 1} de ${steps.length}`}
            >
              <Progress.Track>
                <Progress.Range />
              </Progress.Track>
            </Progress.Root>
          </Stack>
          <Steps.Root
            step={stepIndex + 1}
            count={steps.length}
            hideBelow="md"
          >
            <Steps.List>
              {steps.map((item, index) => (
                <Steps.Item key={item.id} index={index + 1}>
                  <Steps.Indicator />
                  <Steps.Title>{item.title}</Steps.Title>
                  <Steps.Separator />
                </Steps.Item>
              ))}
            </Steps.List>
          </Steps.Root>

          <Stack mt={8} gap={4}>
            <Heading
              as="h2"
              size="md"
              ref={stepTitleRef}
              tabIndex={-1}
              outline="none"
            >
              {currentStep.title}
            </Heading>

            {stepId === "contact" && (
              <StepContact
                userEmail={user?.email ?? null}
                onNext={(data) => {
                  setContact(data);
                  goNext();
                }}
              />
            )}

            {stepId === "delivery" && (
              <StepDelivery
                data={delivery}
                storefront={storefront}
                onChange={setDelivery}
                onNext={goNext}
                onBack={goBack}
              />
            )}

            {stepId === "address" && (
              <StepAddress
                addresses={addresses}
                initial={address}
                onNext={(data) => {
                  setAddress(data);
                  goNext();
                }}
                onBack={goBack}
                onAddressCreated={(created) =>
                  setAddresses((current) => [
                    ...current.filter((a) => a.id !== created.id),
                    created,
                  ])
                }
              />
            )}

            {stepId === "payment" && (
              <StepPayment
                value={payment.payment_method}
                onChange={(method) => setPayment({ payment_method: method })}
                onNext={goNext}
                onBack={goBack}
                methods={paymentMethods.state}
                onRetryMethods={paymentMethods.retry}
              />
            )}

            {stepId === "review" && contact && delivery.delivery_mode && (
              <StepReview
                contact={contact}
                address={address}
                delivery={{ date: delivery.date, delivery_mode: delivery.delivery_mode }}
                storefront={storefront}
                payment={payment}
                cart={cart}
                onBack={goBack}
                onConfirmed={setPlaced}
              />
            )}
          </Stack>
        </Box>

        <Box flex="1 1 280px" maxW="360px" minW="260px">
          <OrderSummaryPanel cart={cart} />
        </Box>
      </Flex>
    </Container>
  );
}
