import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { renderWithProviders } from "@/test-utils";
import { OnboardingProgress } from "./OnboardingProgress";

describe("OnboardingProgress", () => {
  it("renderiza total segmentos", () => {
    renderWithProviders(<OnboardingProgress step={1} total={4} />);
    expect(screen.getAllByTestId("progress-segment")).toHaveLength(4);
  });

  it("marca como llenos los segmentos hasta el paso actual y el resto como pendientes", () => {
    renderWithProviders(<OnboardingProgress step={2} total={4} />);

    const segments = screen.getAllByTestId("progress-segment");
    expect(segments.map((s) => s.getAttribute("data-filled"))).toEqual([
      "true",
      "true",
      "false",
      "false",
    ]);
  });

  it("con step=0 no hay segmentos llenos y con step=total todos lo están", () => {
    const { unmount } = renderWithProviders(<OnboardingProgress step={0} total={3} />);
    expect(
      screen.getAllByTestId("progress-segment").every((s) => s.getAttribute("data-filled") === "false"),
    ).toBe(true);
    unmount();

    renderWithProviders(<OnboardingProgress step={3} total={3} />);
    expect(
      screen.getAllByTestId("progress-segment").every((s) => s.getAttribute("data-filled") === "true"),
    ).toBe(true);
  });

  it("es aria-hidden: el estado lo comunica el texto del header", () => {
    renderWithProviders(<OnboardingProgress step={1} total={2} />);
    expect(screen.getByTestId("onboarding-progress")).toHaveAttribute("aria-hidden", "true");
  });
});
