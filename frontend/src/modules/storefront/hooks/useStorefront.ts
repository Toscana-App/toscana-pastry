"use client";

import { useEffect, useState } from "react";
import { fetchStorefront } from "../service";
import type { StorefrontInfo } from "../types";

export type StorefrontState =
  | { kind: "loading" }
  | { kind: "ready"; info: StorefrontInfo | null };

/**
 * Loads the pickup data for the checkout. A failed request counts as "not
 * loaded": the customer then reads the WhatsApp fallback, never an error.
 */
export function useStorefront(): StorefrontState {
  const [state, setState] = useState<StorefrontState>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    fetchStorefront()
      .then((info) => {
        if (!cancelled) setState({ kind: "ready", info });
      })
      .catch(() => {
        if (!cancelled) setState({ kind: "ready", info: null });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return state;
}
