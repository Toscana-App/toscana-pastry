import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { useState } from "react";
import { renderWithProviders } from "@/test-utils";
import type { StorefrontState } from "@/modules/storefront/hooks/useStorefront";
import type { DeliveryData } from "./checkoutTypes";
import { StepDelivery } from "./StepDelivery";

// The shop is in Argentina (UTC-3): from 21:00 local, UTC is already tomorrow.
const SHOP_TZ = "America/Argentina/Cordoba";

const NO_STOREFRONT: StorefrontState = { kind: "ready", info: null };
const STOREFRONT: StorefrontState = {
  kind: "ready",
  info: { pickup_address: "Calle de ejemplo 123", pickup_hours: "de lunes a viernes de 9 a 18" },
};

function Harness({
  initial,
  storefront = NO_STOREFRONT,
  onNext = () => {},
}: {
  initial: DeliveryData;
  storefront?: StorefrontState;
  onNext?: () => void;
}) {
  const [data, setData] = useState(initial);
  return (
    <StepDelivery
      data={data}
      storefront={storefront}
      onChange={setData}
      onNext={onNext}
      onBack={() => {}}
    />
  );
}

function renderStep(date = "", mode: DeliveryData["delivery_mode"] = "pickup") {
  renderWithProviders(<Harness initial={{ date, delivery_mode: mode }} />);
  return screen.getByLabelText(mode === "pickup" ? "Fecha de retiro" : "Fecha de entrega") as HTMLInputElement;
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

  it("acepta el día local + 2 como fecha de entrega", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 11, 24, 22, 30));
    const onNext = vi.fn();
    renderWithProviders(
      <Harness initial={{ date: "2026-12-26", delivery_mode: "pickup" }} onNext={onNext} />,
    );

    await userEvent.click(screen.getByRole("button", { name: "Continuar" }));

    expect(onNext).toHaveBeenCalledTimes(1);
  });
});

describe("StepDelivery (modalidad)", () => {
  it("starts with no mode picked", () => {
    renderStep("", null);

    expect(screen.getByRole("radio", { name: /Envío a domicilio/ })).not.toBeChecked();
    expect(screen.getByRole("radio", { name: /Retiro en el local/ })).not.toBeChecked();
  });

  it("keeps Continuar enabled, explains what is missing and focuses the group", async () => {
    const onNext = vi.fn();
    renderWithProviders(<Harness initial={{ date: "", delivery_mode: null }} onNext={onNext} />);
    const continueButton = screen.getByRole("button", { name: "Continuar" });

    expect(continueButton).toBeEnabled();
    await userEvent.click(continueButton);

    expect(onNext).not.toHaveBeenCalled();
    expect(screen.getByText("Elegí cómo recibís tu pedido.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Envío a domicilio/ })).toHaveFocus();
  });

  it("shows the shop's address and hours for pickup", () => {
    renderWithProviders(
      <Harness initial={{ date: "", delivery_mode: null }} storefront={STOREFRONT} />,
    );

    expect(
      screen.getByText("Retirá tu pedido en Calle de ejemplo 123, de lunes a viernes de 9 a 18."),
    ).toBeInTheDocument();
  });

  it("falls back to WhatsApp when the shop data is not loaded", () => {
    renderStep("", null);

    expect(screen.getByText("Te pasamos la dirección por WhatsApp.")).toBeInTheDocument();
  });

  it("names the date after the mode", async () => {
    renderStep("", null);
    expect(screen.getByLabelText("Fecha de entrega")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: /Retiro en el local/ }));

    expect(screen.getByLabelText("Fecha de retiro")).toBeInTheDocument();
  });

  it("never sends the customer back to the address step", async () => {
    renderStep("", "delivery");

    expect(screen.queryByText(/volvé al paso 2/)).not.toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = renderWithProviders(
      <Harness initial={{ date: "", delivery_mode: null }} storefront={STOREFRONT} />,
    );

    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });

  it("says the pickup data failed and offers to retry", async () => {
    const retry = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <Harness initial={{ date: "", delivery_mode: null }} storefront={{ kind: "error", retry }} />,
    );

    expect(screen.getAllByText("No pudimos cargar la dirección de retiro.")).toHaveLength(1);
    expect(screen.getByRole("radio", { name: /Retiro en el local/ })).not.toHaveAccessibleName(
      /No pudimos/,
    );
    await user.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(retry).toHaveBeenCalledOnce();
  });

  it("moves focus to the date when the mode is picked and the date is missing", async () => {
    const user = userEvent.setup();
    renderWithProviders(<Harness initial={{ date: "", delivery_mode: "pickup" }} />);

    await user.click(screen.getByRole("button", { name: "Continuar" }));

    expect(screen.getByLabelText("Fecha de retiro")).toHaveFocus();
  });
});
