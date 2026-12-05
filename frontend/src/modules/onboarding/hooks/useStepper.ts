"use client";

import { useCallback, useState } from "react";

export interface StepperStep {
  id: string;
  isValid?: boolean;
}

export interface UseStepperResult {
  index: number;
  step: StepperStep;
  steps: StepperStep[];
  isFirst: boolean;
  isLast: boolean;
  canProceed: boolean;
  next: () => void;
  back: () => void;
  goTo: (index: number) => void;
}

export function useStepper(steps: StepperStep[]): UseStepperResult {
  const [index, setIndex] = useState(0);

  const step = steps[index];
  const isFirst = index === 0;
  const isLast = index === steps.length - 1;
  const canProceed = step ? step.isValid !== false : false;

  const next = useCallback(() => {
    setIndex((current) => {
      const currentStep = steps[current];
      if (!currentStep || currentStep.isValid === false) return current;
      return Math.min(current + 1, steps.length - 1);
    });
  }, [steps]);

  const back = useCallback(() => {
    setIndex((current) => Math.max(current - 1, 0));
  }, []);

  const goTo = useCallback((target: number) => {
    setIndex(() => Math.max(0, Math.min(target, steps.length - 1)));
  }, [steps.length]);

  return { index, step, steps, isFirst, isLast, canProceed, next, back, goTo };
}
