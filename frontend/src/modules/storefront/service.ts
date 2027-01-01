import { apiFetch } from "@/lib/api";
import { DEFAULT_ALLERGEN_NOTICE } from "@/modules/allergens/allergens";
import type { StorefrontInfo } from "./types";

/** Keeps the pickup data only when both texts came and are not blank. */
export function toStorefrontInfo(raw: unknown): StorefrontInfo | null {
  if (raw === null || typeof raw !== "object") return null;
  const { pickup_address, pickup_hours } = raw as Record<string, unknown>;
  if (typeof pickup_address !== "string" || typeof pickup_hours !== "string") return null;
  if (pickup_address.trim() === "" || pickup_hours.trim() === "") return null;
  return { pickup_address, pickup_hours };
}

/** `GET /storefront` (signed in): `null` while the admin has not loaded it. */
export async function fetchStorefront(): Promise<StorefrontInfo | null> {
  return toStorefrontInfo(await apiFetch<unknown>("/storefront"));
}

/** "Retirá tu pedido en {dirección}, {horario}." or the WhatsApp fallback. */
export function pickupSentence(info: StorefrontInfo | null): string {
  if (!info) return "Te pasamos la dirección por WhatsApp.";
  return `Retirá tu pedido en ${info.pickup_address}, ${info.pickup_hours}.`;
}

/** The admin's trace notice, or the default text when it is missing or blank. */
export function toAllergenNotice(raw: unknown): string {
  const notice = (raw as { allergen_notice?: unknown } | null)?.allergen_notice;
  return typeof notice === "string" && notice.trim() !== "" ? notice : DEFAULT_ALLERGEN_NOTICE;
}

/**
 * Trace notice for the store and the product detail (US-RES-01 S6). A failed
 * request shows the default text: the notice is a safety warning, so it is
 * never left out.
 */
export async function fetchAllergenNotice(): Promise<string> {
  try {
    return toAllergenNotice(await apiFetch<unknown>("/storefront"));
  } catch {
    return DEFAULT_ALLERGEN_NOTICE;
  }
}
