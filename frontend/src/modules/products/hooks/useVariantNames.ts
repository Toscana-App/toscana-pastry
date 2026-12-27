"use client";

import { useEffect, useState } from "react";
import { productsService } from "../service";

/** Variant names already used by other products, offered as suggestions. */
export function useVariantNames(): string[] {
  const [names, setNames] = useState<string[]>([]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const data = await productsService.listVariantNames();
        if (!cancelled) setNames(data.names);
      } catch {
        if (!cancelled) setNames([]);
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  return names;
}
