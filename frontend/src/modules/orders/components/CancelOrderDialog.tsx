"use client";

import {
  Button,
  Dialog,
  Field,
  Link,
  RadioGroup,
  Stack,
  Text,
  Textarea,
} from "@chakra-ui/react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect, useId, useRef, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { PORTAL_CONTACT } from "@/components/portal/PortalFooter";
import { apiErrorCode } from "@/lib/api";
import { cancelMyOrder } from "@/services/ordersService";
import {
  CANCEL_NOTE_MAX,
  CANCEL_REASONS,
  type CancelOrderPayload,
  type CancelReason,
  type OrderDetail,
} from "@/types/orders";
import { cancelOrderSchema, type CancelOrderFormValues } from "../schema";

/** From here on the counter is announced, not before (it would be noise). */
const NOTE_ANNOUNCE_FROM = 180;
const OTHER_REASON: CancelReason = "Otro motivo";

type Failure = "confirmed" | "network" | null;

/** 409 code for an order Toscana confirmed while the dialog was open. */
const ORDER_NOT_CANCELLABLE = "order_not_cancellable";
const EMPTY_FORM: CancelOrderFormValues = { reason: null, note: "" };

export function buildCancelPayload(reason: CancelReason | null, note: string): CancelOrderPayload {
  if (!reason) return {};
  const trimmed = note.trim();
  if (reason === OTHER_REASON && trimmed) return { reason, note: trimmed };
  return { reason };
}

export function CancelOrderDialog({
  order,
  needsReview,
  open,
  onOpenChange,
  onCancelled,
  onConfirmedMeanwhile,
  finalFocusEl,
}: {
  order: Pick<OrderDetail, "code">;
  /** With a payment it is a request Toscana reviews (other texts). */
  needsReview: boolean;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCancelled: (order: OrderDetail) => void;
  /** Toscana confirmed the order while the dialog was open: refresh the list. */
  onConfirmedMeanwhile: () => void;
  /** Element that gets the focus back when the dialog closes. */
  finalFocusEl?: () => HTMLElement | null;
}) {
  const {
    control,
    register,
    handleSubmit,
    reset,
    formState: { isSubmitting: submitting, errors },
  } = useForm<CancelOrderFormValues>({
    resolver: zodResolver(cancelOrderSchema),
    defaultValues: EMPTY_FORM,
  });
  const reason = useWatch({ control, name: "reason" });
  const note = useWatch({ control, name: "note" });
  const [failure, setFailure] = useState<Failure>(null);
  // The backend says why: confirmed, or already cancelled by Toscana.
  const [notCancellableReason, setNotCancellableReason] = useState("");
  const whatsappRef = useRef<HTMLAnchorElement>(null);

  // The Cancel button is gone after a 409: the way out gets the focus.
  useEffect(() => {
    if (failure === "confirmed") whatsappRef.current?.focus();
  }, [failure]);
  const reasonLabelId = useId();
  const noteCountId = useId();

  const close = (next: boolean) => {
    if (submitting) return;
    onOpenChange(next);
    if (!next) {
      reset(EMPTY_FORM);
      setFailure(null);
    }
  };

  const submit = handleSubmit(async (values) => {
    setFailure(null);
    try {
      const updated = await cancelMyOrder(order.code, buildCancelPayload(values.reason, values.note));
      onCancelled(updated);
      onOpenChange(false);
      reset(EMPTY_FORM);
    } catch (error) {
      if (apiErrorCode(error) === ORDER_NOT_CANCELLABLE) {
        setNotCancellableReason(error instanceof Error ? error.message : "");
        setFailure("confirmed");
        onConfirmedMeanwhile();
      } else {
        setFailure("network");
      }
    }
  });

  const title = needsReview
    ? `¿Pedís cancelar el pedido ${order.code}?`
    : `¿Cancelás el pedido ${order.code}?`;
  const confirmLabel = needsReview ? "Pedir cancelación" : "Sí, cancelar";

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(details) => close(details.open)}
      role="alertdialog"
      closeOnInteractOutside={false}
      closeOnEscape={!submitting}
      finalFocusEl={finalFocusEl}
    >
      <Dialog.Backdrop />
      <Dialog.Positioner>
        <Dialog.Content overscrollBehavior="contain" maxW="md" mx={3}>
          <Dialog.Header>
            <Dialog.Title translate="no">{title}</Dialog.Title>
          </Dialog.Header>
          <Dialog.Body>
            <Stack gap={4}>
              <Dialog.Description>
                {needsReview
                  ? "Como ya pagaste, Toscana revisa la cancelación y te escribe por WhatsApp para coordinar la devolución."
                  : "No se puede deshacer. Si cambiás de idea, hacés uno nuevo."}
              </Dialog.Description>

              {failure !== "confirmed" && (
                <Stack gap={3}>
                  <Text id={reasonLabelId} fontWeight="medium">
                    Motivo (opcional)
                  </Text>
                  <Controller
                    control={control}
                    name="reason"
                    render={({ field }) => (
                      <RadioGroup.Root
                        aria-labelledby={reasonLabelId}
                        name={field.name}
                        value={field.value}
                        disabled={submitting}
                        onValueChange={(details) => field.onChange(details.value as CancelReason)}
                      >
                        <Stack gap={2}>
                          {CANCEL_REASONS.map((option) => (
                            <RadioGroup.Item key={option} value={option} minH="44px">
                              <RadioGroup.ItemHiddenInput onBlur={field.onBlur} />
                              <RadioGroup.ItemIndicator />
                              <RadioGroup.ItemText>{option}</RadioGroup.ItemText>
                            </RadioGroup.Item>
                          ))}
                        </Stack>
                      </RadioGroup.Root>
                    )}
                  />
                  {reason === OTHER_REASON && (
                    <Field.Root disabled={submitting} invalid={!!errors.note}>
                      <Field.Label>Contanos el motivo</Field.Label>
                      <Textarea
                        {...register("note")}
                        maxLength={CANCEL_NOTE_MAX}
                        aria-describedby={noteCountId}
                      />
                      <Field.ErrorText>{errors.note?.message}</Field.ErrorText>
                      <Field.HelperText
                        id={noteCountId}
                        aria-live={note.length >= NOTE_ANNOUNCE_FROM ? "polite" : "off"}
                      >
                        {note.length}/{CANCEL_NOTE_MAX}
                      </Field.HelperText>
                    </Field.Root>
                  )}
                </Stack>
              )}

              {failure === "confirmed" && (
                <Text color="fg.error" role="alert">
                  {notCancellableReason || "Este pedido ya no se puede cancelar desde acá."}{" "}
                  Escribinos por WhatsApp.
                </Text>
              )}
              {failure === "network" && (
                <Text color="fg.error" role="alert">
                  No pudimos cancelar el pedido. Probá de nuevo.
                </Text>
              )}
            </Stack>
          </Dialog.Body>
          <Dialog.Footer
            flexDirection={{ base: "column-reverse", md: "row" }}
            alignItems={{ base: "stretch", md: "center" }}
            gap={3}
          >
            {/* data-autofocus: the safe option gets the first focus (alertdialog). */}
            <Button
              data-autofocus
              variant="outline"
              minH="48px"
              disabled={submitting}
              onClick={() => close(false)}
            >
              Volver
            </Button>
            {failure === "confirmed" ? (
              <Button asChild colorPalette="brand" minH="48px">
                <Link
                  ref={whatsappRef}
                  href={PORTAL_CONTACT.whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  Escribir por WhatsApp
                </Link>
              </Button>
            ) : (
              <Button
                colorPalette="red"
                minH="48px"
                loading={submitting}
                loadingText="Cancelando…"
                onClick={() => void submit()}
                type="button"
              >
                {confirmLabel}
              </Button>
            )}
          </Dialog.Footer>
        </Dialog.Content>
      </Dialog.Positioner>
    </Dialog.Root>
  );
}
