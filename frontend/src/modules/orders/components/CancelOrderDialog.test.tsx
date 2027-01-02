import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { renderWithProviders } from "@/test-utils";
import { cancelMyOrder } from "@/services/ordersService";
import type { OrderDetail } from "@/types/orders";
import { buildCancelPayload, CancelOrderDialog } from "./CancelOrderDialog";

vi.mock("@/services/ordersService", () => ({ cancelMyOrder: vi.fn() }));

const cancel = vi.mocked(cancelMyOrder);

function renderDialog({
  needsReview = false,
  onCancelled = vi.fn(),
  onConfirmedMeanwhile = vi.fn(),
  onOpenChange = vi.fn(),
} = {}) {
  renderWithProviders(
    <CancelOrderDialog
      order={{ code: "PED-001" }}
      needsReview={needsReview}
      open
      onOpenChange={onOpenChange}
      onCancelled={onCancelled}
      onConfirmedMeanwhile={onConfirmedMeanwhile}
    />,
  );
  return { onCancelled, onConfirmedMeanwhile, onOpenChange };
}

beforeEach(() => {
  cancel.mockReset();
});

describe("CancelOrderDialog", () => {
  it("asks to cancel without a payment and focuses Volver first", async () => {
    renderDialog();

    const dialog = await screen.findByRole("alertdialog", { name: "¿Cancelás el pedido PED-001?" });
    expect(dialog).toHaveTextContent("No se puede deshacer. Si cambiás de idea, hacés uno nuevo.");
    // The focus trap picks [data-autofocus] first; jsdom has no layout, so the
    // trap itself cannot move focus here and the marker is what we can check.
    expect(screen.getByRole("button", { name: "Volver" })).toHaveAttribute("data-autofocus");
    expect(screen.getByRole("button", { name: "Sí, cancelar" })).toBeInTheDocument();
  });

  it("turns into a request when there is a payment", async () => {
    renderDialog({ needsReview: true });

    const dialog = await screen.findByRole("alertdialog", {
      name: "¿Pedís cancelar el pedido PED-001?",
    });
    expect(dialog).toHaveTextContent(
      "Como ya pagaste, Toscana revisa la cancelación y te escribe por WhatsApp para coordinar la devolución.",
    );
    expect(screen.getByRole("button", { name: "Pedir cancelación" })).toBeInTheDocument();
  });

  it("sends the reason and the note of Otro motivo", async () => {
    const updated = { code: "PED-001", status: "cancelled" } as OrderDetail;
    cancel.mockResolvedValue(updated);
    const user = userEvent.setup();
    const { onCancelled } = renderDialog();

    await user.click(await screen.findByRole("radio", { name: "Otro motivo" }));
    await user.type(screen.getByLabelText("Contanos el motivo"), "Ya no lo necesito");
    expect(screen.getByText("17/200")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Sí, cancelar" }));

    await waitFor(() =>
      expect(cancel).toHaveBeenCalledWith("PED-001", {
        reason: "Otro motivo",
        note: "Ya no lo necesito",
      }),
    );
    expect(onCancelled).toHaveBeenCalledWith(updated);
  });

  it("does not close with Escape while it sends", async () => {
    cancel.mockReturnValue(new Promise(() => {}));
    const user = userEvent.setup();
    const { onOpenChange } = renderDialog();

    await user.click(await screen.findByRole("button", { name: "Sí, cancelar" }));
    await user.keyboard("{Escape}");

    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(screen.getByRole("button", { name: "Volver" })).toBeDisabled();
  });

  it("closes with Escape when idle", async () => {
    const user = userEvent.setup();
    const { onOpenChange } = renderDialog();
    await screen.findByRole("alertdialog");

    await user.keyboard("{Escape}");

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(cancel).not.toHaveBeenCalled();
  });

  it("explains a 409 and offers WhatsApp instead of confirming", async () => {
    cancel.mockImplementation(async () => {
      throw new ApiError(409, "El pedido ya no se puede cancelar.", {
        code: "order_not_cancellable",
        detail: "El pedido ya no se puede cancelar.",
      });
    });
    const user = userEvent.setup();
    const { onConfirmedMeanwhile } = renderDialog();

    await user.click(await screen.findByRole("button", { name: "Sí, cancelar" }));

    expect(
      await screen.findByText(
        "Toscana ya confirmó este pedido, así que no se puede cancelar desde acá. Escribinos por WhatsApp.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Escribir por WhatsApp" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Sí, cancelar" })).not.toBeInTheDocument();
    expect(onConfirmedMeanwhile).toHaveBeenCalledTimes(1);
  });

  it("lets the customer retry after a network error", async () => {
    cancel.mockImplementation(async () => {
      throw new Error("offline");
    });
    const user = userEvent.setup();
    renderDialog();

    await user.click(await screen.findByRole("button", { name: "Sí, cancelar" }));

    expect(await screen.findByText("No pudimos cancelar el pedido. Probá de nuevo.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sí, cancelar" })).toBeEnabled();
  });

  it("has no axe violations", async () => {
    renderDialog();
    const dialog = await screen.findByRole("alertdialog");

    const results = await axe(dialog);
    expect(results.violations).toHaveLength(0);
  });
});

describe("buildCancelPayload", () => {
  it("sends nothing without a reason", () => {
    expect(buildCancelPayload(null, "x")).toEqual({});
  });

  it("drops the note for a listed reason and trims it for Otro motivo", () => {
    expect(buildCancelPayload("Cambié la fecha", "x")).toEqual({ reason: "Cambié la fecha" });
    expect(buildCancelPayload("Otro motivo", "  otro  ")).toEqual({ reason: "Otro motivo", note: "otro" });
    expect(buildCancelPayload("Otro motivo", "   ")).toEqual({ reason: "Otro motivo" });
  });

  it("treats a 409 with another code as a failed try, not as confirmed", async () => {
    cancel.mockImplementation(async () => {
      throw new ApiError(409, "Otra cosa.", { code: "no_cancel_request", detail: "Otra cosa." });
    });
    const user = userEvent.setup();
    const { onConfirmedMeanwhile } = renderDialog();

    await user.click(await screen.findByRole("button", { name: "Sí, cancelar" }));

    expect(await screen.findByText("No pudimos cancelar el pedido. Probá de nuevo.")).toBeInTheDocument();
    expect(onConfirmedMeanwhile).not.toHaveBeenCalled();
  });
});
