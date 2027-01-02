import { DeliveryMode, PaymentMethod } from "@/types/orders";

export interface ContactData {
  name: string;
  phone: string;
  email: string;
}

export interface AddressSelection {
  addressId: string | null;
  line: string;
}

export interface DeliveryData {
  date: string;
  /** `null` until the customer picks one: nothing is preselected (D-D3). */
  delivery_mode: DeliveryMode | null;
}

export interface PaymentData {
  payment_method: PaymentMethod;
}

export type StepId = "contact" | "delivery" | "address" | "payment" | "review";

export interface CheckoutStep {
  id: StepId;
  title: string;
}

const CONTACT: CheckoutStep = { id: "contact", title: "Contacto" };
const DELIVERY: CheckoutStep = { id: "delivery", title: "Entrega" };
const ADDRESS: CheckoutStep = { id: "address", title: "Dirección" };
const PAYMENT: CheckoutStep = { id: "payment", title: "Pago" };
const REVIEW: CheckoutStep = { id: "review", title: "Confirmar" };

/**
 * Steps of the checkout for a delivery mode: the address step only exists for
 * home delivery, so pickup has 4 steps. Before a mode is picked the flow shows
 * the 5 steps of delivery.
 */
export function stepsFor(mode: DeliveryMode | null): CheckoutStep[] {
  return mode === "pickup"
    ? [CONTACT, DELIVERY, PAYMENT, REVIEW]
    : [CONTACT, DELIVERY, ADDRESS, PAYMENT, REVIEW];
}
