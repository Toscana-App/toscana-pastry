import { describe, expect, it, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test-utils";
import { StepReview, CheckoutSuccess } from "./StepReview";
import { ApiError } from "@/lib/api";
import type { CartResponse, OrderDetail } from "@/types/orders";
import type { StorefrontState } from "@/modules/storefront/hooks/useStorefront";
import type { StorefrontInfo } from "@/modules/storefront/types";

const analytics = vi.hoisted(() => ({ trackEvent: vi.fn() }));
const orders = vi.hoisted(() => ({
  createPortalOrder: vi.fn(),
  uploadOrderReceipt: vi.fn(),
}));
const toast = vi.hoisted(() => ({ create: vi.fn() }));

vi.mock("@/lib/analytics", () => ({
  trackEvent: analytics.trackEvent,
}));
vi.mock("@/services/ordersService", () => ({
  createPortalOrder: orders.createPortalOrder,
  uploadOrderReceipt: orders.uploadOrderReceipt,
}));
vi.mock("@/lib/toaster", () => ({
  toaster: { create: toast.create },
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

const ORDER: OrderDetail = {
  id: "ord1",
  code: "#00001",
  customer_id: "c1",
  status: "new",
  date: "2026-11-25",
  payment_method: "cash",
  delivery_mode: "pickup",
  delivery_address: null,
  coupon_code: null,
  discount_amount: null,
  paid: false,
  payment_status: null,
  total: "17500",
  items: [],
  created_at: "2026-11-23T00:00:00Z",
  receipt_uploaded: false,
  receipt_content_type: null,
  receipt_uploaded_at: null,
  receipt_viewed_at: null,
};

const CART_WITH_VARIANTS: CartResponse = {
  ...CART,
  items: [
    {
      line_id: "l1",
      product_id: "p2",
      variant_id: "v1",
      variant_name: "Chocolate",
      name: "Budín mediano",
      unit_price: "9000",
      qty: 2,
      total: "18000",
    },
    {
      line_id: "l2",
      product_id: "p2",
      variant_id: "v2",
      variant_name: "Vainilla",
      name: "Budín mediano",
      unit_price: "8500",
      qty: 1,
      total: "8500",
    },
    ...CART.items,
  ],
};

function renderReview(
  cart: CartResponse = CART,
  storefront: StorefrontInfo | null | StorefrontState = null,
) {
  const state: StorefrontState =
    storefront && "kind" in storefront ? storefront : { kind: "ready", info: storefront };
  const onBack = vi.fn();
  const onConfirmed = vi.fn();
  renderWithProviders(
    <StepReview
      contact={{ name: "Ana", phone: "+5491155550000", email: "ana@test.com" }}
      address={null}
      delivery={{ date: "2026-11-25", delivery_mode: "pickup" }}
      storefront={state}
      payment={{ payment_method: "cash" }}
      cart={cart}
      onBack={onBack}
      onConfirmed={onConfirmed}
    />,
  );
  return { onBack, onConfirmed };
}

describe("StepReview (GA4)", () => {
  it("names the mode and shows the shop's address for pickup", () => {
    renderReview(CART, {
      pickup_address: "Calle de ejemplo 123",
      pickup_hours: "de lunes a viernes de 9 a 18",
    });

    expect(screen.getByText("Retiro en el local")).toBeInTheDocument();
    expect(
      screen.getByText("Retirá tu pedido en Calle de ejemplo 123, de lunes a viernes de 9 a 18."),
    ).toBeInTheDocument();
    expect(screen.queryByText("Retiro en tienda")).not.toBeInTheDocument();
  });

  beforeEach(() => {
    analytics.trackEvent.mockClear();
    orders.createPortalOrder.mockReset();
    toast.create.mockClear();
  });

  it("dispara purchase junto a order_confirmed al confirmar el pedido", async () => {
    orders.createPortalOrder.mockResolvedValueOnce(ORDER);
    const user = userEvent.setup();
    const { onConfirmed } = renderReview();

    await user.click(screen.getByRole("button", { name: "Confirmar pedido" }));

    await waitFor(() =>
      expect(orders.createPortalOrder).toHaveBeenCalled(),
    );
    expect(onConfirmed).toHaveBeenCalledWith(ORDER);
    expect(analytics.trackEvent).toHaveBeenCalledWith(
      "order_confirmed",
      expect.objectContaining({ order_code: "#00001" }),
    );
    expect(analytics.trackEvent).toHaveBeenCalledWith("purchase", {
      transaction_id: "#00001",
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
      payment_method: "cash",
    });
  });

  it("no dispara purchase ni order_confirmed si el pedido falla", async () => {
    orders.createPortalOrder.mockRejectedValueOnce(
      new Error("order_window_closed"),
    );
    const user = userEvent.setup();
    renderReview();

    await user.click(screen.getByRole("button", { name: "Confirmar pedido" }));

    expect(
      await screen.findByText("La ventana de pedidos está cerrada"),
    ).toBeInTheDocument();
    expect(analytics.trackEvent).not.toHaveBeenCalledWith(
      "purchase",
      expect.anything(),
    );
    expect(analytics.trackEvent).not.toHaveBeenCalledWith(
      "order_confirmed",
      expect.anything(),
    );
  });
});

const TRANSFER_ORDER: OrderDetail = {
  ...ORDER,
  payment_method: "transfer",
};

describe("StepReview (datos del local para retiro)", () => {
  it("says the pickup data failed, offers to retry and holds the confirmation", async () => {
    const retry = vi.fn();
    const user = userEvent.setup();
    renderReview(CART, { kind: "error", retry });

    expect(screen.getByText("No pudimos cargar la dirección de retiro.")).toBeInTheDocument();
    expect(screen.queryByText("Te pasamos la dirección por WhatsApp.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirmar pedido" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("holds the confirmation while the pickup data loads", () => {
    renderReview(CART, { kind: "loading" });

    expect(screen.getByRole("button", { name: "Confirmar pedido" })).toBeDisabled();
  });

  it("says WhatsApp only when the shop has no pickup data", () => {
    renderReview(CART, null);

    expect(screen.getByText("Te pasamos la dirección por WhatsApp.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirmar pedido" })).toBeEnabled();
  });
});

describe("CheckoutSuccess (modalidad)", () => {
  it("names the mode and where to pick the order up", () => {
    renderWithProviders(
      <CheckoutSuccess
        order={ORDER}
        storefront={{ pickup_address: "Calle de ejemplo 123", pickup_hours: "de 9 a 18" }}
      />,
    );

    expect(screen.getByText("Retiro en el local")).toBeInTheDocument();
    expect(screen.getByText("Retirá tu pedido en Calle de ejemplo 123, de 9 a 18.")).toBeInTheDocument();
  });

  it("names the mode and the address for home delivery", () => {
    renderWithProviders(
      <CheckoutSuccess
        order={{ ...ORDER, delivery_mode: "delivery", delivery_address: "San Martín 50" }}
      />,
    );

    expect(screen.getByText("Envío a domicilio")).toBeInTheDocument();
    expect(screen.getByText("San Martín 50")).toBeInTheDocument();
  });
});

describe("CheckoutSuccess (comprobante de transferencia)", () => {
  beforeEach(() => {
    orders.uploadOrderReceipt.mockReset();
    toast.create.mockClear();
  });

  function renderSuccess(order: OrderDetail) {
    renderWithProviders(<CheckoutSuccess order={order} />);
  }

  it("muestra la card de warning y el botón para transfer sin comprobante", () => {
    renderSuccess(TRANSFER_ORDER);
    expect(
      screen.getByText(
        "Para confirmar tu pedido, subí el comprobante de la transferencia.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Subir comprobante" }),
    ).toBeInTheDocument();
  });

  it("shows the transfer card with the concept and not the old notice", () => {
    renderSuccess({
      ...TRANSFER_ORDER,
      transfer_instructions: {
        account: {
          alias: "toscana.ejemplo",
          cbu: "0000003110000000000120",
          holder_name: "Nombre del titular",
          bank_name: "Banco de ejemplo",
          holder_cuit: "20123456786",
        },
        amount: "12500.00",
        concept: TRANSFER_ORDER.code,
      },
    });

    expect(
      screen.getByRole("heading", { name: /Transferí .* a esta cuenta/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(`En el concepto, poné ${TRANSFER_ORDER.code}.`),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Subir comprobante" })).toBeInTheDocument();
    expect(screen.queryByText("Pagar por transferencia")).not.toBeInTheDocument();
    expect(screen.queryByText(/Te compartimos los datos bancarios/)).not.toBeInTheDocument();
  });

  it("no muestra la card de comprobante para otros métodos", () => {
    renderSuccess(ORDER);
    expect(
      screen.queryByRole("button", { name: "Subir comprobante" }),
    ).not.toBeInTheDocument();
  });

  it("valida la extensión client-side y no envía archivos no aceptados", async () => {
    renderSuccess(TRANSFER_ORDER);
    // applyAccept: false simula el camino de drag & drop (el file dialog
    // real ya filtra por accept, pero el drop no)
    const user = userEvent.setup({ applyAccept: false });
    await user.click(screen.getByRole("button", { name: "Subir comprobante" }));
    const input = (await screen.findByLabelText(
      "Elegir archivo",
    )) as HTMLInputElement;
    await user.upload(
      input,
      new File(["notas"], "notas.txt", { type: "text/plain" }),
    );
    await user.click(screen.getByRole("button", { name: "Subir" }));
    await waitFor(() =>
      expect(screen.getByText(/Formato no aceptado/i)).toBeInTheDocument(),
    );
    expect(orders.uploadOrderReceipt).not.toHaveBeenCalled();
  });

  it("envía multipart y muestra la pantalla de espera tras 201", async () => {
    orders.uploadOrderReceipt.mockResolvedValueOnce({
      ...TRANSFER_ORDER,
      receipt_uploaded: true,
      receipt_content_type: "application/pdf",
      receipt_uploaded_at: "2026-11-25T12:00:00Z",
    });
    renderSuccess(TRANSFER_ORDER);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Subir comprobante" }));
    const input = (await screen.findByLabelText(
      "Elegir archivo",
    )) as HTMLInputElement;
    await user.upload(
      input,
      new File([new Uint8Array([0x25, 0x50, 0x44, 0x46])], "comprobante.pdf", {
        type: "application/pdf",
      }),
    );
    await user.click(screen.getByRole("button", { name: "Subir" }));
    await waitFor(() =>
      expect(orders.uploadOrderReceipt).toHaveBeenCalledTimes(1),
    );
    expect(orders.uploadOrderReceipt).toHaveBeenCalledWith(
      "ord1",
      expect.any(File),
    );
    expect(
      await screen.findByText("Comprobante en verificación"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("La verificación es manual y toma hasta 24 horas."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Subir comprobante" }),
    ).not.toBeInTheDocument();
  });

  it("muestra un toast si el envío falla", async () => {
    orders.uploadOrderReceipt.mockRejectedValueOnce(
      Object.assign(new Error("receipt_already_uploaded"), { status: 409 }),
    );
    renderSuccess(TRANSFER_ORDER);
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Subir comprobante" }));
    const input = (await screen.findByLabelText(
      "Elegir archivo",
    )) as HTMLInputElement;
    await user.upload(
      input,
      new File([new Uint8Array([0x25, 0x50, 0x44, 0x46])], "c.pdf", {
        type: "application/pdf",
      }),
    );
    await user.click(screen.getByRole("button", { name: "Subir" }));
    await waitFor(() =>
      expect(toast.create).toHaveBeenCalledWith(
        expect.objectContaining({ type: "error" }),
      ),
    );
  });
});

describe("StepReview con sabores (US-SAB-04)", () => {
  beforeEach(() => {
    analytics.trackEvent.mockClear();
    orders.createPortalOrder.mockReset();
    toast.create.mockClear();
  });

  it("muestra cada línea con su sabor y manda variant_id solo en las que tienen", async () => {
    orders.createPortalOrder.mockResolvedValueOnce(ORDER);
    const user = userEvent.setup();
    renderReview(CART_WITH_VARIANTS);

    expect(screen.getByText("Budín mediano · Chocolate × 2")).toBeInTheDocument();
    expect(screen.getByText("Budín mediano · Vainilla × 1")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Confirmar pedido" }));

    await waitFor(() => expect(orders.createPortalOrder).toHaveBeenCalled());
    const payload = orders.createPortalOrder.mock.calls[0][0] as {
      items: Record<string, unknown>[];
    };
    expect(payload.items).toEqual([
      { product_id: "p2", variant_id: "v1", quantity: 2, portion_note: "" },
      { product_id: "p2", variant_id: "v2", quantity: 1, portion_note: "" },
      { product_id: "p1", quantity: 1, portion_note: "" },
    ]);
    expect(analytics.trackEvent).toHaveBeenCalledWith(
      "purchase",
      expect.objectContaining({
        items: expect.arrayContaining([
          expect.objectContaining({ item_id: "p2", item_variant: "Chocolate", quantity: 2 }),
        ]),
      }),
    );
  });

  it("si un sabor ya no está disponible, el aviso lo nombra", async () => {
    orders.createPortalOrder.mockRejectedValueOnce(
      new ApiError(422, "x", { detail: { code: "variant_not_available", variant_id: "v2" } }),
    );
    const user = userEvent.setup();
    renderReview(CART_WITH_VARIANTS);

    await user.click(screen.getByRole("button", { name: "Confirmar pedido" }));

    await waitFor(() =>
      expect(toast.create).toHaveBeenCalledWith(
        expect.objectContaining({ title: "Budín mediano · Vainilla ya no está disponible" }),
      ),
    );
  });
});
