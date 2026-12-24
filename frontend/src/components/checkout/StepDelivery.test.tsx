import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithProviders } from "@/test-utils";
import { StepDelivery } from "./StepDelivery";

// The shop is in Argentina (UTC-3): from 21:00 local, UTC is already tomorrow.
const SHOP_TZ = "America/Argentina/Cordoba";

function renderStep(date = "") {
  renderWithProviders(
    <StepDelivery
      data={{ date, delivery_mode: "pickup" }}
      addressSet={false}
      onChange={() => {}}
      onNext={() => {}}
      onBack={() => {}}
    />,
  );
  return screen.getByLabelText("Fecha de entrega") as HTMLInputElement;
}

describe("StepDelivery (fecha mínima)", () => {
  const originalTz = process.env.TZ;

  beforeAll(() => {
    process.env.TZ = SHOP_TZ;
  });

  afterAll(() => {
    process.env.TZ = originalTz;
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("a la noche cuenta los 2 días desde la fecha local, no desde UTC", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 24, 22, 30));

    const input = renderStep();

    expect(input.min).toBe("2026-12-26");
    expect(input.max).toBe("2027-03-24");
  });

  it("acepta el día local + 2 como fecha de entrega", () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 24, 22, 30));

    renderStep("2026-12-26");

    expect(screen.getByRole("button", { name: "Continuar" })).toBeEnabled();
  });
});
