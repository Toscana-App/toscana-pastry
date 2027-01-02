import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderWithProviders as render } from "../../test-utils";
import { StepAddress } from "./StepAddress";
import type { Address } from "@/types/orders";

vi.mock("@/services/ordersService", () => ({
  createMyAddress: vi.fn(),
}));
vi.mock("@/lib/toaster", () => ({
  toaster: { create: vi.fn() },
}));

const savedAddress: Address = {
  id: "addr-1",
  street_line_1: "Av. Corrientes 1234",
  street_line_2: null,
  city: "Buenos Aires",
  postal_code: "C1042",
  province: "CABA",
  phone: null,
  is_default: false,
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

const defaultAddress: Address = {
  ...savedAddress,
  id: "addr-2",
  street_line_1: "San Martín 50",
  is_default: true,
};

function renderStep(addresses: Address[], onNext = vi.fn(), initial = null) {
  render(
    <StepAddress addresses={addresses} initial={initial} onNext={onNext} onBack={vi.fn()} onAddressCreated={vi.fn()} />,
  );
  return onNext;
}

describe("StepAddress", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("opens the new-address form when the 'new' radio is activated by keyboard", async () => {
    renderStep([savedAddress]);

    const radios = screen.getAllByRole("radio");
    const newRadio = radios[radios.length - 1];
    fireEvent.focus(newRadio);
    fireEvent.click(newRadio);

    await waitFor(() => {
      expect(screen.getByText("Calle y número *")).toBeInTheDocument();
    });
  });

  it("preselects the default address", () => {
    renderStep([savedAddress, defaultAddress]);

    expect(screen.getByRole("radio", { name: /San Martín 50/ })).toBeChecked();
  });

  it("does not move on when an address is picked, only with Continuar", async () => {
    const onNext = renderStep([savedAddress, defaultAddress]);

    fireEvent.click(screen.getByRole("radio", { name: /Av\. Corrientes 1234/ }));
    expect(onNext).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Continuar" }));
    expect(onNext).toHaveBeenCalledWith(expect.objectContaining({ addressId: "addr-1" }));
  });

  it("moves the selection with the arrow keys without leaving the step", async () => {
    const onNext = renderStep([savedAddress, defaultAddress]);

    screen.getByRole("radio", { name: /San Martín 50/ }).focus();
    await userEvent.keyboard("{ArrowUp}");

    expect(onNext).not.toHaveBeenCalled();
  });

  it("opens the form straight away without saved addresses", () => {
    renderStep([]);

    expect(screen.getByText("Calle y número *")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Guardar y continuar" })).toBeInTheDocument();
  });

  it("no longer offers to skip the address", () => {
    renderStep([savedAddress]);

    expect(screen.queryByText(/Omitir \(retiro\)/)).not.toBeInTheDocument();
    expect(screen.queryByText(/sin dirección \(retiro\)/)).not.toBeInTheDocument();
  });

  it("has no axe violations", async () => {
    const { container } = render(
      <StepAddress addresses={[savedAddress, defaultAddress]} initial={null} onNext={vi.fn()} onBack={vi.fn()} onAddressCreated={vi.fn()} />,
    );
    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
