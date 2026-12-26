import { beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import { renderWithProviders } from "@/test-utils";
import { weeklyService } from "../weekly.service";
import type { WeeklySummary } from "../types";
import { WeeklySummaryView } from "./WeeklySummaryView";

vi.mock("@/lib/analytics", () => ({ trackEvent: vi.fn() }));
vi.mock("../weekly.service", () => ({
  weeklyService: { get: vi.fn(), exportCsv: vi.fn(), exportPdf: vi.fn() },
}));

const SUMMARY: WeeklySummary = {
  week: { from: "2026-12-07", to: "2026-12-13" },
  items: [
    { id: "o1", customer: "Ana", date: "2026-12-08", items_count: 2, total: 500000, paid: true, payment_method: "cash" },
    { id: "o2", customer: "Beto", date: "2026-12-09", items_count: 1, total: 200000, paid: false, payment_method: "cash" },
  ],
  products: [
    { product_id: "p1", product_name: "Budín mediano", variant_id: null, variant_name: null, display_name: "Budín mediano", qty: 1, orders: 1 },
    { product_id: "p1", product_name: "Budín mediano", variant_id: "v1", variant_name: "Chocolate", display_name: "Budín mediano · Chocolate", qty: 3, orders: 2 },
  ],
  totals: { amount: 700000, paid: 500000, unpaid: 200000 },
};

beforeEach(() => {
  vi.mocked(weeklyService.get).mockReset();
});

describe("WeeklySummaryView (US-SAB-05)", () => {
  it("muestra la lista por pedido y los totales como hoy, y debajo las filas por producto y sabor", async () => {
    vi.mocked(weeklyService.get).mockResolvedValue(SUMMARY);
    renderWithProviders(<WeeklySummaryView />);

    expect(await screen.findByText("Ana")).toBeInTheDocument();
    expect(screen.getByText("Beto")).toBeInTheDocument();
    expect(screen.getByText("Pendiente")).toBeInTheDocument();

    const section = screen.getByRole("region", { name: "Por producto y sabor" });
    const rows = within(section).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell").map((c) => c.textContent))).toEqual([
      ["Budín mediano", "1", "1"],
      ["Budín mediano · Chocolate", "3", "2"],
    ]);
  });

  it("sin filas por producto no muestra la sección", async () => {
    vi.mocked(weeklyService.get).mockResolvedValue({ ...SUMMARY, products: [] });
    renderWithProviders(<WeeklySummaryView />);

    expect(await screen.findByText("Ana")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Por producto y sabor" })).not.toBeInTheDocument();
  });
});
