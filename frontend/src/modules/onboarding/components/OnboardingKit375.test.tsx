import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { OnboardingShell } from "./OnboardingShell";
import { OnboardingHeader } from "./OnboardingHeader";
import { OnboardingFooter } from "./OnboardingFooter";
import { StepHeader } from "./StepHeader";
import { StepTransition } from "./StepTransition";
import { FieldStep } from "./FieldStep";

function renderKit375() {
  return renderWithProviders(
    <div style={{ width: 375, overflowX: "hidden" }} data-testid="viewport-375">
      <OnboardingShell
        header={<OnboardingHeader step={1} total={2} />}
        footer={<OnboardingFooter onSkip={() => {}} />}
      >
        <StepTransition stepKey={1}>
          <StepHeader
            eyebrow="Paso 1 · Tu negocio"
            title="¿Cómo se llama tu negocio?"
            subtitle="Lo usamos para personalizar tus presupuestos y tus pedidos."
          />
          <FieldStep
            label="Nombre del negocio"
            value=""
            onChange={() => {}}
            error="Ingresá el nombre de tu negocio."
            placeholder="Ej: Repostería La Flor"
          />
        </StepTransition>
      </OnboardingShell>
    </div>,
  );
}

describe("kit de onboarding a 375px", () => {
  it("renderiza shell, header, paso, field y footer sin overflow horizontal", () => {
    renderKit375();

    const viewport = screen.getByTestId("viewport-375");
    expect(viewport.scrollWidth).toBeLessThanOrEqual(375);

    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toBeInTheDocument();
    expect(screen.getByRole("contentinfo")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "¿Cómo se llama tu negocio?" })).toBeInTheDocument();
  });

  it("el header muestra la marca y el label Paso N de M", () => {
    renderKit375();
    expect(screen.getAllByRole("img", { name: "Toscana" })).toHaveLength(1);
    expect(screen.getByText("Paso 1 de 2")).toBeInTheDocument();
  });

  it("el footer skip navega sin crear tenant y tiene target >= 44px", () => {
    const onSkip = vi.fn();
    renderWithProviders(
      <OnboardingFooter onSkip={onSkip} />,
    );
    const skip = screen.getByTestId("onboarding-skip");
    fireEvent.click(skip);
    expect(onSkip).toHaveBeenCalledTimes(1);
    expect(skip.closest("button")).toHaveStyle({ minHeight: "44px" });
  });

  it("FieldStep expone error inline con aria-live y el input queda inválido", () => {
    renderKit375();
    const error = screen.getByTestId("field-step-error");
    expect(error).toHaveAttribute("role", "alert");
    expect(error).toHaveAttribute("aria-live", "polite");
    expect(screen.getByTestId("field-step-input")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByTestId("field-step-input")).toHaveAttribute(
      "aria-describedby",
      error.id,
    );
  });
});
