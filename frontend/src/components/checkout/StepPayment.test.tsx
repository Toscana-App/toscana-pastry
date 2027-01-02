import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "jest-axe";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import type { PaymentMethodsState } from "@/modules/payments/hooks/usePaymentMethods";
import type { PaymentMethod } from "@/types/orders";
import { StepPayment } from "./StepPayment";

// Fake values only.
const ACCOUNT = {
  alias: "toscana.ejemplo",
  cbu: "0000003110000000000120",
  holder_name: "Nombre del titular",
  bank_name: "Banco de ejemplo",
  holder_cuit: "20123456786",
};

const WITH_TRANSFER: PaymentMethodsState = {
  kind: "ready",
  data: { methods: ["mercadopago", "cash", "transfer"], transfer_account: ACCOUNT },
};

const WITHOUT_TRANSFER: PaymentMethodsState = {
  kind: "ready",
  data: { methods: ["mercadopago", "cash"], transfer_account: null },
};

function Harness({
  methods,
  initial = "cash",
  onRetry = () => {},
  onNext = () => {},
}: {
  methods: PaymentMethodsState;
  initial?: PaymentMethod;
  onRetry?: () => void;
  onNext?: () => void;
}) {
  const [value, setValue] = useState<PaymentMethod>(initial);
  return (
    <StepPayment
      value={value}
      onChange={setValue}
      onNext={onNext}
      onBack={() => {}}
      methods={methods}
      onRetryMethods={onRetry}
    />
  );
}

describe("StepPayment", () => {
  it("hides Transferencia when the service does not return it", () => {
    renderWithProviders(<Harness methods={WITHOUT_TRANSFER} />);

    expect(screen.getByRole("radio", { name: /Efectivo/ })).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: /Transferencia/ })).not.toBeInTheDocument();
  });

  // The order does not exist yet and its amount can differ from the cart's,
  // so the account and the amount show only once the order is confirmed.
  it("does not show where or how much to transfer before the order exists", async () => {
    renderWithProviders(<Harness methods={WITH_TRANSFER} />);

    await userEvent.click(screen.getByRole("radio", { name: /Transferencia/ }));

    expect(screen.getByRole("radio", { name: /Transferencia/ })).toBeChecked();
    expect(screen.queryByText("toscana.ejemplo")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /Transferí/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Copiar/ })).not.toBeInTheDocument();
  });

  it("lets the keyboard pick Transferencia like the mouse does", async () => {
    renderWithProviders(<Harness methods={WITH_TRANSFER} />);
    const radio = screen.getByRole("radio", { name: /Transferencia/ });

    act(() => radio.focus());
    await userEvent.keyboard(" ");

    expect(radio).toBeChecked();
  });

  it("describes the transfer option in voseo", () => {
    renderWithProviders(<Harness methods={WITH_TRANSFER} />);

    expect(
      screen.getByText("Transferencia bancaria. Te mostramos los datos y el monto cuando confirmás el pedido, y quedan en Mis pedidos."),
    ).toBeInTheDocument();
  });

  it("shows a skeleton while the methods load and blocks Continuar", () => {
    renderWithProviders(<Harness methods={{ kind: "loading" }} />);

    expect(screen.getByLabelText("Cargando medios de pago")).toHaveAttribute(
      "aria-busy",
      "true",
    );
    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
  });

  it("keeps Mercado Pago and cash on error and offers Reintentar", async () => {
    const onRetry = vi.fn();
    renderWithProviders(<Harness methods={{ kind: "error" }} onRetry={onRetry} />);

    expect(screen.getByText("No pudimos cargar los datos para transferir.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Efectivo/ })).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: /Transferencia/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("does not continue with Transferencia once it is no longer offered", () => {
    renderWithProviders(<Harness methods={WITHOUT_TRANSFER} initial="transfer" />);

    expect(screen.getByRole("button", { name: "Continuar" })).toBeDisabled();
    expect(screen.queryByText("toscana.ejemplo")).not.toBeInTheDocument();
  });

  it("has no axe violations with the transfer card open", async () => {
    const { container } = renderWithProviders(
      <Harness methods={WITH_TRANSFER} initial="transfer" />,
    );

    const results = await axe(container);
    expect(results.violations).toHaveLength(0);
  });
});
