import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useStepper } from "./useStepper";

const STEPS = [
  { id: "name", isValid: false },
  { id: "city", isValid: true },
];

describe("useStepper", () => {
  it("arranca en el primer paso con isFirst=true e isLast=false", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    expect(result.current.index).toBe(0);
    expect(result.current.isFirst).toBe(true);
    expect(result.current.isLast).toBe(false);
  });

  it("canProceed refleja la validación del paso actual", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    expect(result.current.canProceed).toBe(false);

    act(() => {
      result.current.goTo(1);
    });
    expect(result.current.canProceed).toBe(true);
    expect(result.current.isLast).toBe(true);
  });

  it("next no avanza si el paso actual es inválido (gate)", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    act(() => {
      result.current.next();
    });
    expect(result.current.index).toBe(0);
  });

  it("next avanza cuando el paso es válido y no pasa del último", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    act(() => {
      result.current.goTo(1);
    });
    act(() => {
      result.current.next();
    });
    expect(result.current.index).toBe(1);
  });

  it("back retrocede y no baja del primero", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    act(() => {
      result.current.back();
    });
    expect(result.current.index).toBe(0);

    act(() => {
      result.current.goTo(1);
    });
    act(() => {
      result.current.back();
    });
    expect(result.current.index).toBe(0);
    expect(result.current.isFirst).toBe(true);
  });

  it("goTo clampea fuera de rango", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    act(() => {
      result.current.goTo(99);
    });
    expect(result.current.index).toBe(1);
    act(() => {
      result.current.goTo(-5);
    });
    expect(result.current.index).toBe(0);
  });
});
