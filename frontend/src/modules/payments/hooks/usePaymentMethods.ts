"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchPaymentMethods } from "../service";
import type { PaymentMethodsResponse } from "../types";

export type PaymentMethodsState =
  | { kind: "loading" }
  | { kind: "ready"; data: PaymentMethodsResponse }
  | { kind: "error" };

export interface UsePaymentMethodsResult {
  state: PaymentMethodsState;
  retry: () => void;
}

/** Loads the checkout's payment methods; `retry` loads them again. */
export function usePaymentMethods(): UsePaymentMethodsResult {
  const [requestKey, setRequestKey] = useState(0);
  const [result, setResult] = useState<{
    key: number;
    state: PaymentMethodsState;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchPaymentMethods()
      .then((data) => {
        if (!cancelled) setResult({ key: requestKey, state: { kind: "ready", data } });
      })
      .catch(() => {
        if (!cancelled) setResult({ key: requestKey, state: { kind: "error" } });
      });
    return () => {
      cancelled = true;
    };
  }, [requestKey]);

  const retry = useCallback(() => setRequestKey((key) => key + 1), []);

  // Loading is derived: a result for an older request is not current.
  const state: PaymentMethodsState =
    result && result.key === requestKey ? result.state : { kind: "loading" };
  return { state, retry };
}
