import { describe, expect, it, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import { CheckoutFlow } from "./CheckoutFlow";
import type { CartResponse } from "@/types/orders";

const analytics = vi.hoisted(() => ({ trackEvent: vi.fn() }));
const services = vi.hoisted(() => ({
  fetchCart: vi.fn(),
  fetchMyAddresses: vi.fn(),
  createMyAddress: vi.fn(),
}));
const toast = vi.hoisted(() => ({ create: vi.fn() }));

vi.mock("@/lib/analytics", () => ({
  trackEvent: analytics.trackEvent,
}));
vi.mock("@/services/cartService", () => ({
  fetchCart: services.fetchCart,
}));
vi.mock("@/services/ordersService", () => ({
  fetchMyAddresses: services.fetchMyAddresses,
  createMyAddress: services.createMyAddress,
}));
vi.mock("@/modules/payments/service", () => ({
  fetchPaymentMethods: vi.fn(async () => ({
    methods: ["mercadopago", "cash"],
    transfer_account: null,
  })),
}));
vi.mock("@/modules/storefront/service", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/modules/storefront/service")>()),
  fetchStorefront: vi.fn(async () => ({
    pickup_address: "Calle de ejemplo 123",
    pickup_hours: "de lunes a viernes de 9 a 18",
  })),
}));
vi.mock("@/lib/toaster", () => ({
  toaster: { create: toast.create },
}));
vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { role: "customer", email: "cliente@test.com" } }),
}));
vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),

  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), back: vi.fn() }),
}));

const CART: CartResponse = {
  audience: "consumidor_final",
  items: [
    {
      line_id: "line-p1",
      product_id: "p1",
      name: "Torta de chocolate",
      unit_price: "17500",
      qty: 1,
      total: "17500",
    },
  ],
  subtotal: "17500",
  total: "17500",
  discount_amount: "0",
  coupon: null,
};

describe("CheckoutFlow (GA4)", () => {
  beforeEach(() => {
    analytics.trackEvent.mockClear();
    services.fetchCart.mockReset();
    services.fetchMyAddresses.mockReset();
    toast.create.mockClear();
  });

  it("dispara begin_checkout una vez con value, currency e items del carrito", async () => {
    services.fetchCart.mockResolvedValue(CART);
    services.fetchMyAddresses.mockResolvedValue({ items: [] });

    renderWithProviders(<CheckoutFlow />);

    await screen.findByText("Finalizar pedido");
    await waitFor(() =>
      expect(analytics.trackEvent).toHaveBeenCalledWith("begin_checkout", {
        value: 17500,
        currency: "ARS",
        items: [
          {
            item_id: "p1",
            item_name: "Torta de chocolate",
            price: 17500,
            quantity: 1,
            currency: "ARS",
          },
        ],
      }),
    );
    expect(analytics.trackEvent).toHaveBeenCalledTimes(1);
  });

  it("no dispara begin_checkout con carrito vacío", async () => {
    services.fetchCart.mockResolvedValue({ ...CART, items: [] });
    services.fetchMyAddresses.mockResolvedValue({ items: [] });

    renderWithProviders(<CheckoutFlow />);

    expect(
      await screen.findByText("Tu carrito está vacío"),
    ).toBeInTheDocument();
    expect(analytics.trackEvent).not.toHaveBeenCalledWith(
      "begin_checkout",
      expect.anything(),
    );
  });
});

describe("CheckoutFlow (envío o retiro)", () => {
  const ADDRESS = {
    id: "addr-1",
    street_line_1: "San Martín 50",
    street_line_2: null,
    city: null,
    postal_code: null,
    province: null,
    phone: null,
    is_default: true,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  };

  beforeEach(() => {
    services.fetchCart.mockReset();
    services.fetchMyAddresses.mockReset();
    services.fetchCart.mockResolvedValue(CART);
    services.fetchMyAddresses.mockResolvedValue({ items: [ADDRESS] });
  });

  function inTwoWeeks(): string {
    const d = new Date();
    d.setDate(d.getDate() + 14);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  async function passContact(user: ReturnType<typeof userEvent.setup>) {
    await screen.findByText("Finalizar pedido");
    await user.type(screen.getByLabelText("Nombre"), "Ana");
    await user.type(screen.getByLabelText("Teléfono (WhatsApp)"), "+5491155550000");
    await user.click(screen.getByRole("button", { name: "Continuar" }));
    await screen.findByText("¿Cómo recibís tu pedido?");
  }

  async function pickMode(user: ReturnType<typeof userEvent.setup>, mode: RegExp) {
    await user.click(screen.getByRole("radio", { name: mode }));
    const date = screen.getByLabelText(/Fecha de (entrega|retiro)/);
    await user.clear(date);
    await user.type(date, inTwoWeeks());
    await user.click(screen.getByRole("button", { name: "Continuar" }));
  }

  it("asks for Entrega second and has 4 steps with pickup", async () => {
    const user = userEvent.setup();
    renderWithProviders(<CheckoutFlow />);

    await passContact(user);
    expect(screen.getByText("Paso 2 de 5 · Entrega")).toBeInTheDocument();

    await pickMode(user, /Retiro en el local/);

    expect(await screen.findByText("Paso 3 de 4 · Pago")).toBeInTheDocument();
    expect(screen.queryByText("Calle y número *")).not.toBeInTheDocument();
  });

  it("asks for the address after Entrega with home delivery", async () => {
    const user = userEvent.setup();
    renderWithProviders(<CheckoutFlow />);

    await passContact(user);
    await pickMode(user, /Envío a domicilio/);

    expect(await screen.findByText("Paso 3 de 5 · Dirección")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /San Martín 50/ })).toBeChecked();
  });

  it("keeps the date and the address after switching to pickup and back", async () => {
    const user = userEvent.setup();
    renderWithProviders(<CheckoutFlow />);

    await passContact(user);
    await pickMode(user, /Envío a domicilio/);
    await screen.findByText("Paso 3 de 5 · Dirección");
    await user.click(screen.getByRole("button", { name: "Continuar" }));
    await screen.findByText("Paso 4 de 5 · Pago");
    await user.click(screen.getByRole("button", { name: "Volver" }));
    await user.click(screen.getByRole("button", { name: "Volver" }));
    await screen.findByText("Paso 2 de 5 · Entrega");

    expect(screen.getByLabelText("Fecha de entrega")).toHaveValue(inTwoWeeks());
    await user.click(screen.getByRole("radio", { name: /Retiro en el local/ }));
    expect(screen.getByLabelText("Fecha de retiro")).toHaveValue(inTwoWeeks());
    await user.click(screen.getByRole("radio", { name: /Envío a domicilio/ }));
    await user.click(screen.getByRole("button", { name: "Continuar" }));

    expect(await screen.findByText("Paso 3 de 5 · Dirección")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /San Martín 50/ })).toBeChecked();
  });

  it("keeps a new address picked after going back to Dirección", async () => {
    const created = { ...ADDRESS, id: "addr-2", street_line_1: "Belgrano 900", is_default: false };
    services.createMyAddress.mockResolvedValue({ address: created });
    const user = userEvent.setup();
    renderWithProviders(<CheckoutFlow />);

    await passContact(user);
    await pickMode(user, /Envío a domicilio/);
    await screen.findByText("Paso 3 de 5 · Dirección");
    await user.click(screen.getByRole("radio", { name: /Usar una nueva dirección/ }));
    await user.type(screen.getByLabelText(/Calle y número/), "Belgrano 900");
    await user.click(screen.getByRole("button", { name: "Guardar y continuar" }));
    await screen.findByText("Paso 4 de 5 · Pago");
    await user.click(screen.getByRole("button", { name: "Volver" }));

    await screen.findByText("Paso 3 de 5 · Dirección");
    expect(screen.getByRole("radio", { name: /Belgrano 900/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /San Martín 50/ })).not.toBeChecked();
  });

  it("moves focus to the step title when the step changes", async () => {
    const user = userEvent.setup();
    renderWithProviders(<CheckoutFlow />);

    await passContact(user);

    expect(screen.getByRole("heading", { level: 2, name: "Entrega" })).toHaveFocus();
  });
});
