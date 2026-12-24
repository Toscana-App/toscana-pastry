import { describe, expect, it, vi } from "vitest";
import userEvent from "@testing-library/user-event";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "@/test-utils";
import { fetchCoupons, setCouponStatus } from "@/services/leadsService";
import CouponsAdmin from "./CouponsAdmin";

vi.mock("@/services/leadsService", () => ({
  fetchCoupons: vi.fn(),
  setCouponStatus: vi.fn(),
  createCoupon: vi.fn(),
  deleteCoupon: vi.fn(),
}));

const coupon = {
  id: "c1",
  code: "VERANO20",
  type: "percent" as const,
  value: "20",
  uses: 0,
  max_uses: null,
  status: "active" as const,
};

describe("CouponsAdmin status switch", () => {
  it("is a named, keyboard-operable control that pauses the coupon", async () => {
    vi.mocked(fetchCoupons).mockResolvedValue({ items: [coupon], total: 1 } as never);
    vi.mocked(setCouponStatus).mockResolvedValue({} as never);
    renderWithProviders(<CouponsAdmin />);

    const toggle = await screen.findByRole("checkbox", { name: "Activar/pausar VERANO20" });
    expect(toggle).toBeChecked();
    toggle.focus();
    await userEvent.keyboard(" ");

    expect(setCouponStatus).toHaveBeenCalledWith("c1", "paused");
  });
});
