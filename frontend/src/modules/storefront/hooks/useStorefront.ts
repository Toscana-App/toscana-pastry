"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchStorefront } from "../service";
import type { StorefrontInfo } from "../types";

export type StorefrontState =
  | { kind: "loading" }
  | { kind: "ready"; info: StorefrontInfo | null }
  | { kind: "error"; retry: () => void };

/**
 * Loads the pickup data for the checkout. A failed request is an error the
 * customer sees, with a retry (docs/frontend: loading, error and empty are
 * three different states).
 */
export function useStorefront(): StorefrontState {
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<
    { attempt: number; ok: true; info: StorefrontInfo | null } | { attempt: number; ok: false } | null
  >(null);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    let cancelled = false;
    fetchStorefront()
      .then((info) => {
        if (!cancelled) setResult({ attempt, ok: true, info });
      })
      .catch(() => {
        if (!cancelled) setResult({ attempt, ok: false });
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  // A result from an older attempt means the new one is still loading.
  if (!result || result.attempt !== attempt) return { kind: "loading" };
  return result.ok ? { kind: "ready", info: result.info } : { kind: "error", retry };
}
