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
      amount="12500.00"
    />
  );
}

describe("StepPayment", () => {
  it("hides Transferencia when the service does not return it", () => {
    renderWithProviders(<Harness methods={WITHOUT_TRANSFER} />);

    expect(screen.getByRole("radio", { name: /Efectivo/ })).toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: /Transferencia/ })).not.toBeInTheDocument();
  });

  it("shows the transfer card once Transferencia is picked", async () => {
    renderWithProviders(<Harness methods={WITH_TRANSFER} />);
    expect(screen.queryByText("Alias")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("radio", { name: /Transferencia/ }));

    expect(screen.getByRole("radio", { name: /Transferencia/ })).toBeChecked();
    expect(
      screen.getByRole("heading", { name: /Transferí .*12\.500,00 a esta cuenta/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("toscana.ejemplo")).toBeInTheDocument();
  });

  it("lets the keyboard pick Transferencia like the mouse does", async () => {
    renderWithProviders(<Harness methods={WITH_TRANSFER} />);
    const radio = screen.getByRole("radio", { name: /Transferencia/ });

    act(() => radio.focus());
    await userEvent.keyboard(" ");

    expect(radio).toBeChecked();
    expect(screen.getByText("toscana.ejemplo")).toBeInTheDocument();
  });

  it("describes the transfer option in voseo", () => {
    renderWithProviders(<Harness methods={WITH_TRANSFER} />);

    expect(
      screen.getByText("Transferencia bancaria. Te mostramos los datos acá y en Mis pedidos."),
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
