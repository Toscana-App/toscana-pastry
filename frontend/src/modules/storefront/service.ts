import { apiFetch } from "@/lib/api";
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
  // The admin may end the hours with a period; the sentence adds its own.
  const hours = info.pickup_hours.trim().replace(/\.+$/, "");
  return `Retirá tu pedido en ${info.pickup_address}, ${hours}.`;
}
