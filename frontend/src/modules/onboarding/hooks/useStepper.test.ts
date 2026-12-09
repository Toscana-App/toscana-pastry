import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useStepper } from "./useStepper";

const STEPS = [
  { id: "name", isValid: false },
  { id: "city", isValid: true },
];

// Variante con el primer paso valido: permite avanzar con next() y probar
// la navegacion completa con solo el contrato publico.
const STEPS_OK = [
  { id: "name", isValid: true },
  { id: "city", isValid: false },
];

describe("useStepper", () => {
  it("arranca en el primer paso con isFirst=true e isLast=false", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    expect(result.current.index).toBe(0);
    expect(result.current.isFirst).toBe(true);
    expect(result.current.isLast).toBe(false);
  });

  it("canProceed refleja la validacion del paso actual", () => {
    const { result } = renderHook(() => useStepper(STEPS_OK));
    expect(result.current.canProceed).toBe(true);

    act(() => {
      result.current.next();
    });
    expect(result.current.canProceed).toBe(false);
    expect(result.current.isLast).toBe(true);
  });

  it("next no avanza si el paso actual es invalido (gate)", () => {
    const { result } = renderHook(() => useStepper(STEPS));
    act(() => {
      result.current.next();
    });
    expect(result.current.index).toBe(0);
  });

  it("next avanza cuando el paso es valido y no pasa del ultimo", () => {
    const { result } = renderHook(() => useStepper(STEPS_OK));
    act(() => {
      result.current.next();
    });
    expect(result.current.index).toBe(1);

    act(() => {
      result.current.next();
    });
    expect(result.current.index).toBe(1);
  });

  it("back retrocede y no baja del primero", () => {
    const { result } = renderHook(() => useStepper(STEPS_OK));
    act(() => {
      result.current.next();
    });
    expect(result.current.index).toBe(1);

    act(() => {
      result.current.back();
    });
    expect(result.current.index).toBe(0);
    expect(result.current.isFirst).toBe(true);

    act(() => {
      result.current.back();
    });
    expect(result.current.index).toBe(0);
  });
});
