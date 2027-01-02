import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api";
import { orderConflictMessage } from "./conflicts";

describe("orderConflictMessage", () => {
  it("says in Spanish that a cancelled order can no longer be paid", () => {
    const error = new ApiError(409, "order_not_payable", { detail: "order_not_payable" });
    expect(orderConflictMessage(error)).toBe(
      "Este pedido ya no se puede pagar: se canceló o cambió de estado.",
    );
  });

  it("says in Spanish that the order no longer takes receipts", () => {
    const error = new ApiError(409, "receipt_order_terminal", { detail: "receipt_order_terminal" });
    expect(orderConflictMessage(error)).toBe(
      "Este pedido ya no acepta comprobantes: se canceló o ya se entregó.",
    );
  });

  it("returns null for another error", () => {
    expect(orderConflictMessage(new ApiError(409, "otra", { detail: "otra" }))).toBeNull();
    expect(orderConflictMessage(new ApiError(500, "order_not_payable", { detail: "order_not_payable" }))).toBeNull();
    expect(orderConflictMessage(new Error("x"))).toBeNull();
  });
});
