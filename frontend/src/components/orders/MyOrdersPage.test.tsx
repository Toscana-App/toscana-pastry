import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders as render } from "../../test-utils";
import MyOrdersPage from "./MyOrdersPage";
import type { OrderDetail } from "@/types/orders";

vi.mock("@/services/ordersService", () => ({
  fetchMyOrders: vi.fn(),
  fetchMyOrderByCode: vi.fn(),
  initOrderPayment: vi.fn(),
  uploadOrderReceipt: vi.fn(),
  cancelMyOrder: vi.fn(),
}));
vi.mock("goey-toast", () => ({
  gooeyToast: { success: vi.fn(), error: vi.fn() },
}));
vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),

  useRouter: vi.fn(() => ({ push: vi.fn() })),
}));

import {
  cancelMyOrder,
  fetchMyOrderByCode,
  fetchMyOrders,
  initOrderPayment,
} from "@/services/ordersService";
import { gooeyToast } from "goey-toast";
import { ApiError } from "@/lib/api";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";

function makeOrder(overrides: Partial<OrderDetail> = {}): OrderDetail {
  return {
    id: "o1",
    code: "PED-001",
    customer_id: "c1",
    status: "confirmed",
    date: "2026-11-01T12:00:00Z",
    payment_method: "cash",
    delivery_mode: "pickup",
    delivery_address: null,
    coupon_code: null,
    discount_amount: null,
    paid: false,
    payment_status: null,
    total: "12345.50",
    items: [
      {
        product_id: "p1",
        product_name: "Torta",
        quantity: 2,
        unit_price: "3000.00",
        portion_note: "",
        total: "6000.00",
      },
    ],
    created_at: "2026-11-01T12:00:00Z",
    receipt_uploaded: false,
    receipt_content_type: null,
    receipt_uploaded_at: null,
    receipt_viewed_at: null,
    ...overrides,
  };
}

const normalize = (text: string | null) =>
  (text ?? "").replace(/\s/g, " ");

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchMyOrders).mockResolvedValue({
    orders: [makeOrder(), makeOrder({ id: "o2", code: "PED-002", status: "delivered" })],
    total: 2,
    page: 1,
    page_size: 10,
  });
  vi.mocked(fetchMyOrderByCode).mockResolvedValue(makeOrder());
});

describe("MyOrdersPage", () => {
  it("renders each order as a card with code, status and formatted total", async () => {
    render(<MyOrdersPage />);

    expect(await screen.findByText("PED-001")).toBeInTheDocument();
    expect(screen.getByText("PED-002")).toBeInTheDocument();
    expect(screen.getByText("Confirmado")).toBeInTheDocument();
    expect(screen.getByText("Entregado")).toBeInTheDocument();
    const totals = screen.getAllByText((_, el) =>
      /\$\s?12\.345,50/.test(normalize(el?.textContent ?? "")) &&
      el?.tagName === "SPAN" &&
      el.children.length === 0
    );
    expect(totals.length).toBeGreaterThan(0);
  });

  it("renders the status with a Chakra Status indicator", async () => {
    const { container } = render(<MyOrdersPage />);
    await screen.findByText("PED-001");
    expect(container.querySelectorAll(".chakra-status__root").length).toBe(2);
    expect(container.querySelectorAll(".chakra-status__indicator").length).toBe(2);
  });

  it("expands the detail and formats item amounts in ARS", async () => {
    render(<MyOrdersPage />);
    await screen.findByText("PED-001");

    const [button] = screen.getAllByRole("button", { name: "Ver detalle" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(button);

    expect(await screen.findByText(/Torta × 2/)).toBeInTheDocument();
    await waitFor(() => expect(button).toHaveAttribute("aria-expanded", "true"));
    expect(
      screen.getAllByText((_, el) =>
        /\$\s?6\.000,00/.test(normalize(el?.textContent ?? "")) &&
        el?.children.length === 0
      ).length
    ).toBeGreaterThan(0);
  });

  it("muestra el sabor de cada ítem y los pedidos viejos sin sabor igual (US-SAB-04)", async () => {
    vi.mocked(fetchMyOrderByCode).mockResolvedValue(
      makeOrder({
        items: [
          {
            product_id: "p2",
            product_name: "Budín",
            variant_id: "v1",
            variant_name: "Chocolate",
            display_name: "Budín · Chocolate",
            quantity: 2,
            unit_price: "3000.00",
            portion_note: "",
            total: "6000.00",
          },
          {
            product_id: "p2",
            product_name: "Budín",
            variant_id: "v2",
            variant_name: "Vainilla",
            display_name: "Budín · Vainilla",
            quantity: 1,
            unit_price: "2800.00",
            portion_note: "",
            total: "2800.00",
          },
          {
            product_id: "p1",
            product_name: "Torta",
            quantity: 1,
            unit_price: "3000.00",
            portion_note: "",
            total: "3000.00",
          },
        ],
      }),
    );
    render(<MyOrdersPage />);
    await screen.findByText("PED-001");

    const [button] = screen.getAllByRole("button", { name: "Ver detalle" });
    fireEvent.click(button);

    expect(await screen.findByText("Budín · Chocolate × 2")).toBeInTheDocument();
    expect(screen.getByText("Budín · Vainilla × 1")).toBeInTheDocument();
    expect(screen.getByText("Torta × 1")).toBeInTheDocument();
  });

  it("shows the error alert", async () => {
    vi.mocked(fetchMyOrders).mockRejectedValue(new Error("boom"));
    render(<MyOrdersPage />);
    expect(await screen.findByText("boom")).toBeInTheDocument();
  });

  it("shows the empty state", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({ orders: [], total: 0, page: 1, page_size: 10 });
    render(<MyOrdersPage />);
    expect(await screen.findByText("Todavía no tenés pedidos")).toBeInTheDocument();
  });

  it("paginates", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({
      orders: [makeOrder()],
      total: 25,
      page: 1,
      page_size: 10,
    });
    render(<MyOrdersPage />);
    await screen.findByText("PED-001");
    fireEvent.click(screen.getByRole("button", { name: "Siguiente" }));
    await waitFor(() => expect(fetchMyOrders).toHaveBeenCalledWith(2, 10));
  });
  it("renders a page heading inside a main landmark", async () => {
    render(<MyOrdersPage />);
    await screen.findByRole("heading", { name: "Mis pedidos" });
    expect(screen.getByRole("main")).toBeInTheDocument();
  });

  it("shows the empty state with a catalog CTA", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({ orders: [], total: 0, page: 1, page_size: 10 });
    render(<MyOrdersPage />);
    expect(await screen.findByRole("link", { name: "Ver catálogo" })).toBeInTheDocument();
  });

  it("surfaces a toast when loading the order detail fails", async () => {
    const { gooeyToast } = await import("goey-toast");
    vi.mocked(fetchMyOrderByCode).mockRejectedValue(new Error("detail-boom"));
    render(<MyOrdersPage />);
    await screen.findByText("PED-001");
    const [button] = screen.getAllByRole("button", { name: "Ver detalle" });
    fireEvent.click(button);
    await waitFor(() => expect(vi.mocked(gooeyToast.error)).toHaveBeenCalled());
  });

  it("muestra el botón de comprobante para transfer sin comprobante", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({
      orders: [makeOrder({ payment_method: "transfer" })],
      total: 1,
      page: 1,
      page_size: 10,
    });
    render(<MyOrdersPage />);
    expect(
      await screen.findByRole("button", { name: "Subir comprobante" }),
    ).toBeInTheDocument();
  });

  it("shows the transfer card only when the order carries transfer_instructions", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({
      orders: [
        makeOrder({
          code: "PED-001",
          payment_method: "transfer",
          transfer_instructions: {
            account: {
              alias: "toscana.ejemplo",
              cbu: "0000003110000000000120",
              holder_name: "Nombre del titular",
              bank_name: "Banco de ejemplo",
              holder_cuit: "20123456786",
            },
            amount: "12500.00",
            concept: "PED-001",
          },
        }),
        makeOrder({ id: "o2", code: "PED-002", payment_method: "transfer" }),
      ],
      total: 2,
      page: 1,
      page_size: 10,
    });
    render(<MyOrdersPage />);

    expect(await screen.findByText("En el concepto, poné PED-001.")).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { name: /Transferí .* a esta cuenta/ })).toHaveLength(1);
    expect(screen.getAllByRole("button", { name: "Subir comprobante" })).toHaveLength(2);
  });

  it("muestra el indicador de verificación para transfer con comprobante pendiente", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({
      orders: [
        makeOrder({
          payment_method: "transfer",
          receipt_uploaded: true,
          receipt_content_type: "application/pdf",
          receipt_uploaded_at: "2026-11-01T13:00:00Z",
        }),
      ],
      total: 1,
      page: 1,
      page_size: 10,
    });
    render(<MyOrdersPage />);
    expect(
      await screen.findByText("Comprobante en verificación"),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Subir comprobante" }),
    ).not.toBeInTheDocument();
  });

  it("no muestra UI de comprobante para métodos que no son transfer", async () => {
    render(<MyOrdersPage />);
    await screen.findByText("PED-001");
    expect(
      screen.queryByRole("button", { name: "Subir comprobante" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("Comprobante en verificación"),
    ).not.toBeInTheDocument();
  });

  it("offers Cancelar pedido only on a new order", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({
      orders: [
        makeOrder({ id: "o1", code: "PED-001", status: "new" }),
        makeOrder({ id: "o2", code: "PED-002", status: "confirmed" }),
      ],
      total: 2,
      page: 1,
      page_size: 10,
    });
    render(<MyOrdersPage />);

    expect(await screen.findAllByRole("button", { name: "Cancelar pedido" })).toHaveLength(1);
    expect(screen.getByText("Para cambios, escribinos por WhatsApp.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Escribir por WhatsApp" })).toBeInTheDocument();
  });

  it("shows the result in the card and drops the payment button after cancelling", async () => {
    const order = makeOrder({
      id: "o1",
      code: "PED-001",
      status: "new",
      payment_method: "mercadopago",
      payment_status: null,
    });
    vi.mocked(fetchMyOrders).mockResolvedValue({ orders: [order], total: 1, page: 1, page_size: 10 });
    vi.mocked(cancelMyOrder).mockResolvedValue({ ...order, status: "cancelled", cancelled_by: "customer" });
    const user = userEvent.setup();
    render(<MyOrdersPage />);

    expect(await screen.findByRole("button", { name: "Pagar con Mercado Pago" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancelar pedido" }));
    await user.click(await screen.findByRole("button", { name: "Sí, cancelar" }));

    expect(await screen.findByText("Cancelaste el pedido.")).toBeInTheDocument();
    expect(screen.getByText("Cancelado")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pagar con Mercado Pago" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancelar pedido" })).not.toBeInTheDocument();
  });

  it("says why a cancelled order can no longer be paid and reloads the list", async () => {
    const order = makeOrder({ status: "new", payment_method: "mercadopago", payment_status: null });
    vi.mocked(fetchMyOrders).mockResolvedValue({ orders: [order], total: 1, page: 1, page_size: 10 });
    vi.mocked(initOrderPayment).mockRejectedValue(
      new ApiError(409, "order_not_payable", { detail: "order_not_payable" }),
    );
    const user = userEvent.setup();
    render(<MyOrdersPage />);

    await user.click(await screen.findByRole("button", { name: "Pagar con Mercado Pago" }));

    await waitFor(() =>
      expect(gooeyToast.error).toHaveBeenCalledWith("¡Ups! No se pudo iniciar el pago", {
        description: "Este pedido ya no se puede pagar: se canceló o cambió de estado.",
      }),
    );
    await waitFor(() => expect(fetchMyOrders).toHaveBeenCalledTimes(2));
  });

  it("lets the reloaded list replace the card's cancel result", async () => {
    const mine = makeOrder({ id: "o1", code: "PED-001", status: "new", payment_method: "cash" });
    const other = makeOrder({
      id: "o2",
      code: "PED-002",
      status: "new",
      payment_method: "mercadopago",
      payment_status: null,
    });
    vi.mocked(fetchMyOrders)
      .mockResolvedValueOnce({ orders: [mine, other], total: 2, page: 1, page_size: 10 })
      .mockResolvedValue({
        orders: [{ ...mine, status: "cancelled", cancelled_by: "admin" }, other],
        total: 2,
        page: 1,
        page_size: 10,
      });
    vi.mocked(cancelMyOrder).mockResolvedValue({ ...mine, status: "cancelled", cancelled_by: "customer" });
    vi.mocked(initOrderPayment).mockRejectedValue(
      new ApiError(409, "order_not_payable", { detail: "order_not_payable" }),
    );
    const user = userEvent.setup();
    render(<MyOrdersPage />);

    await user.click((await screen.findAllByRole("button", { name: "Cancelar pedido" }))[0]);
    await user.click(await screen.findByRole("button", { name: "Sí, cancelar" }));
    expect(await screen.findByText("Cancelaste el pedido.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Pagar con Mercado Pago" }));

    await waitFor(() => expect(screen.queryByText("Cancelaste el pedido.")).not.toBeInTheDocument());
  });

  it("shows Cancelación pedida after a request on a paid order", async () => {
    const order = makeOrder({ id: "o1", code: "PED-001", status: "new", paid: true });
    vi.mocked(fetchMyOrders).mockResolvedValue({ orders: [order], total: 1, page: 1, page_size: 10 });
    vi.mocked(cancelMyOrder).mockResolvedValue({ ...order, cancel_requested: true });
    const user = userEvent.setup();
    render(<MyOrdersPage />);

    await user.click(await screen.findByRole("button", { name: "Cancelar pedido" }));
    await user.click(await screen.findByRole("button", { name: "Pedir cancelación" }));

    expect(await screen.findByText("Cancelación pedida")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Recibimos tu solicitud de cancelación. Como ya pagaste, te escribimos por WhatsApp para coordinar la devolución.",
      ),
    ).toBeInTheDocument();
  });

  it("names the ready status after the delivery mode", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({
      orders: [
        makeOrder({ id: "o1", code: "PED-001", status: "pending_delivery", delivery_mode: "pickup" }),
        makeOrder({ id: "o2", code: "PED-002", status: "pending_delivery", delivery_mode: "delivery" }),
        makeOrder({ id: "o3", code: "PED-003", status: "preparing" }),
      ],
      total: 3,
      page: 1,
      page_size: 10,
    });
    render(<MyOrdersPage />);

    expect(await screen.findByText("Listo para retirar")).toBeInTheDocument();
    expect(screen.getByText("Listo para enviar")).toBeInTheDocument();
    expect(screen.getByText("En preparación")).toBeInTheDocument();
    expect(screen.queryByText(/Pendiente (preparación|entrega)/)).not.toBeInTheDocument();
  });

  it("keeps a single main landmark in the empty state", async () => {
    vi.mocked(fetchMyOrders).mockResolvedValue({ orders: [], total: 0, page: 1, page_size: 10 });
    const { container } = render(<MyOrdersPage />);

    await screen.findByText("Todavía no tenés pedidos");
    expect(screen.getAllByRole("main")).toHaveLength(1);
    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
