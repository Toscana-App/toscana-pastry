"use client";

import { useEffect, useState } from "react";
import { fetchAllergenNotice } from "@/modules/storefront/service";
import { DEFAULT_ALLERGEN_NOTICE } from "../allergens";

/** The trace notice; the default text shows until (and unless) the admin's arrives. */
export function useAllergenNotice(): string {
  const [notice, setNotice] = useState(DEFAULT_ALLERGEN_NOTICE);

  useEffect(() => {
    let cancelled = false;
    void fetchAllergenNotice().then((text) => {
      if (!cancelled) setNotice(text);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return notice;
}
