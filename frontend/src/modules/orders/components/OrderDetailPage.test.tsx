import { ApiError } from "@/lib/api";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders as render } from "@/test-utils";
import { ordersService } from "../service";
import type { OrderDetail, OrderStatus } from "../types";
import { OrderDetailPage } from "./OrderDetailPage";

vi.mock("@/contexts/AuthContext", () => ({
  useAuth: () => ({ user: { id: "u1", name: "Admin", role: "admin" } }),
}));
vi.mock("../service", () => ({
  ordersService: {
    getDetail: vi.fn(),
    changeStatus: vi.fn(),
    markPaid: vi.fn(),
    whatsapp: vi.fn(),
    confirmReceipt: vi.fn(),
    rejectReceipt: vi.fn(),
    deleteReceipt: vi.fn(),
    dismissCancelRequest: vi.fn(),
  },
  receiptUrl: (orderId: string) => `/api/v1/orders/${orderId}/receipt`,
}));
vi.mock("@/modules/invoicing/service", () => ({
  invoicesService: { create: vi.fn(), downloadPdf: vi.fn() },
}));
vi.mock("@/router/navigation", () => ({
  Link: ({ children, href }: { children: React.ReactNode; href: string }) => (
    <a href={href}>{children}</a>
  ),
}));

function makeOrder(
  status: OrderStatus,
  overrides: Partial<OrderDetail> = {},
): OrderDetail {
  return {
    id: "o1",
    customer: { id: "c1", name: "María", phone: "1155550000" },
    date: "2026-11-01",
    status,
    margin_pct: null,
    items: [],
    total: 100000,
    paid: false,
    whatsapp_sent_at: null,
    created_at: "2026-11-01T12:00:00Z",
    updated_at: "2026-11-01T12:00:00Z",
    invoice: null,
    payment_method: "cash",
    receipt_uploaded: false,
    receipt_content_type: null,
    receipt_uploaded_at: null,
    receipt_viewed_at: null,
    cancel_requested: false,
    cancelled_by: null,
    cancel_reason: null,
    cancel_note: null,
    ...overrides,
  };
}

function transferOrder(overrides: Partial<OrderDetail> = {}): OrderDetail {
  return makeOrder("new", {
    payment_method: "transfer",
    receipt_uploaded: true,
    receipt_content_type: "image/jpeg",
    receipt_uploaded_at: "2026-11-25T12:00:00Z",
    receipt_viewed_at: null,
    ...overrides,
  });
}

async function renderFor(status: OrderStatus) {
  vi.mocked(ordersService.getDetail).mockResolvedValue(makeOrder(status));
  render(<OrderDetailPage orderId="o1" />);
  // Espera a que el detalle cargue (botones de transición dependen del status).
  await waitFor(() => {
    expect(
      screen.getByText(/Pendiente|Confirmado|Nuevo|Entregado|Cancelado/),
    ).toBeTruthy();
  });
}

const transitionButtons = () =>
  screen.queryAllByText(/^Pasar a /).map((el) => el.textContent ?? "");

beforeEach(() => {
  vi.clearAllMocks();
});

describe("OrderDetailPage — botones de transición por estado (admin)", () => {
  it("new: solo 'Pasar a confirmado'", async () => {
    await renderFor("new");
    expect(transitionButtons()).toEqual(["Pasar a confirmado"]);
  });

  it("confirmed: 'Pasar a pendiente preparación' + 'Pasar a cancelado'", async () => {
    await renderFor("confirmed");
    expect(transitionButtons().sort()).toEqual(
      ["Pasar a cancelado", "Pasar a pendiente preparación"].sort(),
    );
  });

  it("preparing: 'Pasar a pendiente entrega' + 'Pasar a cancelado'", async () => {
    await renderFor("preparing");
    expect(transitionButtons().sort()).toEqual(
      ["Pasar a cancelado", "Pasar a pendiente entrega"].sort(),
    );
  });

  it("pending_delivery: solo 'Pasar a entregado' (no se cancela)", async () => {
    await renderFor("pending_delivery");
    expect(transitionButtons()).toEqual(["Pasar a entregado"]);
  });

  it("delivered (terminal): sin botones de transición", async () => {
    await renderFor("delivered");
    expect(transitionButtons()).toEqual([]);
  });

  it("cancelled (terminal): sin botones de transición", async () => {
    await renderFor("cancelled");
    expect(transitionButtons()).toEqual([]);
  });
});

describe("OrderDetailPage — comprobante de transferencia (S7)", () => {
  function renderDetail(detail: OrderDetail) {
    vi.mocked(ordersService.getDetail).mockResolvedValue(detail);
    render(<OrderDetailPage orderId="o1" />);
  }

  it("muestra el banner con preview de imagen y botones Confirmar/Rechazar", async () => {
    renderDetail(transferOrder());
    expect(
      await screen.findByText("Comprobante de transferencia cargado"),
    ).toBeInTheDocument();
    const img = screen.getByRole("img", { name: /comprobante/i });
    expect(img).toHaveAttribute("src", expect.stringContaining("/orders/o1/receipt"));
    expect(
      screen.getByRole("button", { name: "Confirmar comprobante" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Rechazar comprobante" }),
    ).toBeInTheDocument();
  });

  it("PDF: enlace en nueva pestaña en vez de preview inline", async () => {
    renderDetail(transferOrder({ receipt_content_type: "application/pdf" }));
    await screen.findByText("Comprobante de transferencia cargado");
    const link = screen.getByRole("link", { name: /ver comprobante/i });
    expect(link).toHaveAttribute("href", expect.stringContaining("/orders/o1/receipt"));
    expect(link).toHaveAttribute("target", "_blank");
    expect(
      screen.queryByRole("img", { name: /comprobante/i }),
    ).not.toBeInTheDocument();
  });

  it("Confirmar: llama al endpoint y actualiza el detalle a pagado", async () => {
    vi.mocked(ordersService.confirmReceipt).mockResolvedValue(
      transferOrder({ paid: true }),
    );
    renderDetail(transferOrder());
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirmar comprobante" }),
    );
    await waitFor(() =>
      expect(ordersService.confirmReceipt).toHaveBeenCalledWith("o1"),
    );
    expect(await screen.findByText("Pago registrado")).toBeInTheDocument();
  });

  it("Rechazar: diálogo de irreversibilidad (cancela el pedido) y llama al endpoint", async () => {
    vi.mocked(ordersService.rejectReceipt).mockResolvedValue(
      makeOrder("cancelled", { payment_method: "transfer", receipt_uploaded: true }),
    );
    renderDetail(transferOrder());
    fireEvent.click(
      await screen.findByRole("button", { name: "Rechazar comprobante" }),
    );
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(/cancela/i);
    fireEvent.click(screen.getByRole("button", { name: "Rechazar" }));
    await waitFor(() =>
      expect(ordersService.rejectReceipt).toHaveBeenCalledWith("o1"),
    );
  });

  it("delivered: botón fantasma 'Borrar comprobante' con diálogo de confirmación", async () => {
    vi.mocked(ordersService.deleteReceipt).mockResolvedValue(undefined);
    renderDetail(transferOrder({ status: "delivered", paid: true }));
    expect(
      screen.queryByText("Comprobante de transferencia cargado"),
    ).not.toBeInTheDocument();
    fireEvent.click(
      await screen.findByRole("button", { name: "Borrar comprobante" }),
    );
    await screen.findByRole("alertdialog");
    fireEvent.click(screen.getByRole("button", { name: "Borrar" }));
    await waitFor(() =>
      expect(ordersService.deleteReceipt).toHaveBeenCalledWith("o1"),
    );
  });

  it("comprobante pendiente: sin botón 'Marcar pagado' (el flujo es el comprobante)", async () => {
    renderDetail(transferOrder());
    await screen.findByText("Comprobante de transferencia cargado");
    expect(
      screen.queryByRole("button", { name: "Marcar pagado" }),
    ).not.toBeInTheDocument();
  });

  it("transfer sin comprobante: 'Marcar pagado' deshabilitado con ayuda visible", async () => {
    renderDetail(makeOrder("new", { payment_method: "transfer" }));
    await waitFor(() =>
      expect(screen.getByText(/Nuevo|Confirmado/)).toBeTruthy(),
    );
    const btn = screen.getByRole("button", { name: "Marcar pagado" });
    expect(btn).toBeDisabled();
    expect(btn).not.toHaveAttribute("title");
    expect(
      screen.getByText(/aún no cargó el comprobante de la transferencia/i),
    ).toBeInTheDocument();
  });

  it("cash sin comprobante: 'Marcar pagado' habilitado", async () => {
    renderDetail(makeOrder("new"));
    const btn = await screen.findByRole("button", { name: "Marcar pagado" });
    expect(btn).toBeEnabled();
  });
});

describe("OrderDetailPage — sabor por ítem (US-SAB-05)", () => {
  const flavoredItem = {
    product_id: "p1",
    product_name: "Budín mediano",
    variant_id: "v1",
    variant_name: "Chocolate",
    display_name: "Budín mediano · Chocolate",
    qty: 2,
    portions: 8,
    note: "",
    complete: true,
    missing_ingredients: [],
    price: {
      materials: 0, waste: 0, materials_con_merma: 0, labor: 0, gas: 0,
      base: 1000, margin_pct: 100, final: 2000, rounded: 2000,
    },
    lines: [],
    rounded: 4000,
  };

  it("el detalle dice el producto y su sabor", async () => {
    vi.mocked(ordersService.getDetail).mockResolvedValue(
      makeOrder("confirmed", { items: [flavoredItem] }),
    );
    render(<OrderDetailPage orderId="o1" />);
    expect(await screen.findByText("Budín mediano · Chocolate")).toBeInTheDocument();
  });

  it("la factura precarga la descripción con el sabor", async () => {
    vi.mocked(ordersService.getDetail).mockResolvedValue(
      makeOrder("delivered", { items: [flavoredItem], paid: true }),
    );
    render(<OrderDetailPage orderId="o1" />);
    fireEvent.click(await screen.findByRole("button", { name: "Facturar" }));
    await waitFor(() =>
      expect(screen.getAllByText("Budín mediano · Chocolate").length).toBeGreaterThan(1),
    );
  });
});

describe("OrderDetailPage — solicitud de cancelación (US-CAN-01)", () => {
  function renderDetail(detail: OrderDetail) {
    vi.mocked(ordersService.getDetail).mockResolvedValue(detail);
    render(<OrderDetailPage orderId="o1" />);
  }

  const requested = () =>
    makeOrder("new", {
      cancel_requested: true,
      cancel_reason: "Otro motivo",
      cancel_note: "Cambio de planes",
    });

  it("shows the request with its reason and both answers", async () => {
    renderDetail(requested());

    expect(await screen.findByText("El cliente pidió cancelar este pedido")).toBeInTheDocument();
    expect(screen.getByText(/Motivo: Otro motivo \(Cambio de planes\)/)).toBeInTheDocument();
    expect(screen.getByText("Cancelación pedida")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancelar pedido" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Descartar solicitud" })).toBeInTheDocument();
  });

  it("dismisses the request", async () => {
    vi.mocked(ordersService.dismissCancelRequest).mockResolvedValue(makeOrder("new"));
    renderDetail(requested());

    fireEvent.click(await screen.findByRole("button", { name: "Descartar solicitud" }));

    await waitFor(() => expect(ordersService.dismissCancelRequest).toHaveBeenCalledWith("o1"));
    await waitFor(() =>
      expect(screen.queryByText("El cliente pidió cancelar este pedido")).not.toBeInTheDocument(),
    );
  });

  it("has no accessibility violations with a pending request", async () => {
    vi.mocked(ordersService.getDetail).mockResolvedValue(requested());
    const { container } = render(<OrderDetailPage orderId="o1" />);

    await screen.findByRole("button", { name: "Descartar solicitud" });
    expect((await axe(container)).violations).toHaveLength(0);
  });

  it("shows the backend's 409 message and reloads the order when a request is pending", async () => {
    const detail =
      "El cliente pidió cancelar este pedido. Aceptá o descartá la solicitud antes de confirmarlo.";
    vi.mocked(ordersService.changeStatus).mockRejectedValue(
      new ApiError(409, detail, { code: "cancel_request_pending", detail }),
    );
    renderDetail(requested());

    fireEvent.click(await screen.findByRole("button", { name: "Pasar a confirmado" }));
    const dialog = await screen.findByRole("alertdialog");
    fireEvent.click(within(dialog).getAllByRole("button").at(-1)!);

    expect(await screen.findByText(detail)).toBeInTheDocument();
    await waitFor(() => expect(ordersService.getDetail).toHaveBeenCalledTimes(2));
  });

  it("does not reload the order on a 409 with another code", async () => {
    const detail = "El pedido ya no se puede confirmar.";
    vi.mocked(ordersService.changeStatus).mockRejectedValue(
      new ApiError(409, detail, { code: "order_not_cancellable", detail }),
    );
    renderDetail(requested());

    fireEvent.click(await screen.findByRole("button", { name: "Pasar a confirmado" }));
    const dialog = await screen.findByRole("alertdialog");
    fireEvent.click(within(dialog).getAllByRole("button").at(-1)!);

    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(ordersService.getDetail).toHaveBeenCalledTimes(1);
  });

  it("marks a payment that came in after cancelling", async () => {
    renderDetail(
      makeOrder("cancelled", { paid: true, cancelled_by: "customer", paid_after_cancel: true }),
    );

    expect(await screen.findAllByText("Pagado después de cancelar")).not.toHaveLength(0);
    expect(screen.getByText("Cancelado por el cliente")).toBeInTheDocument();
  });

  it("does not say paid after cancelling when the payment came first", async () => {
    renderDetail(
      makeOrder("cancelled", {
        paid: true,
        cancelled_by: "admin",
        cancel_requested: true,
        paid_after_cancel: false,
      }),
    );

    await screen.findAllByText("Cancelado a pedido del cliente");
    expect(screen.queryByText("Pagado después de cancelar")).not.toBeInTheDocument();
  });

  it("reloads the order on a 409 cancel_request_pending when confirming the receipt", async () => {
    const detail =
      "El cliente pidió cancelar este pedido. Aceptá o descartá la solicitud antes de confirmarlo.";
    vi.mocked(ordersService.confirmReceipt).mockRejectedValue(
      new ApiError(409, detail, { code: "cancel_request_pending", detail }),
    );
    vi.mocked(ordersService.getDetail)
      .mockResolvedValueOnce(makeOrder("new", { payment_method: "transfer", receipt_uploaded: true }))
      .mockResolvedValueOnce(requested());
    render(<OrderDetailPage orderId="o1" />);

    fireEvent.click(await screen.findByRole("button", { name: "Confirmar comprobante" }));

    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Descartar solicitud" })).toBeInTheDocument();
  });

  it("reloads the order on a 409 cancel_request_pending when marking it paid", async () => {
    const detail =
      "El cliente pidió cancelar este pedido. Aceptá o descartá la solicitud antes de confirmarlo.";
    vi.mocked(ordersService.markPaid).mockRejectedValue(
      new ApiError(409, detail, { code: "cancel_request_pending", detail }),
    );
    vi.mocked(ordersService.getDetail)
      .mockResolvedValueOnce(makeOrder("new"))
      .mockResolvedValueOnce(requested());
    render(<OrderDetailPage orderId="o1" />);

    fireEvent.click(await screen.findByRole("button", { name: "Marcar pagado" }));

    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Descartar solicitud" })).toBeInTheDocument();
  });

  it("says in Spanish that the order is already paid", async () => {
    vi.mocked(ordersService.markPaid).mockRejectedValue(
      new ApiError(409, "order_already_paid", { detail: "order_already_paid" }),
    );
    renderDetail(makeOrder("new"));

    fireEvent.click(await screen.findByRole("button", { name: "Marcar pagado" }));

    expect(await screen.findByText("El pedido ya está marcado como pagado.")).toBeInTheDocument();
  });

  it("hides Confirmar comprobante while a cancellation request waits", async () => {
    renderDetail({ ...requested(), payment_method: "transfer", receipt_uploaded: true });

    await screen.findByRole("button", { name: "Descartar solicitud" });
    expect(screen.queryByRole("button", { name: "Confirmar comprobante" })).not.toBeInTheDocument();
  });

  it("names an accepted request as cancelled at the customer's request", async () => {
    renderDetail(makeOrder("cancelled", { cancelled_by: "admin", cancel_requested: true }));

    expect(await screen.findByText("Cancelado a pedido del cliente")).toBeInTheDocument();
  });
});
