
import { UserRole } from "@/types/auth";

export const PORTAL_ROLES: readonly UserRole[] = ["negocio", "customer"];

export function isPortalRole(role: UserRole | undefined | null): boolean {
  return role !== undefined && role !== null && PORTAL_ROLES.includes(role);
}

export interface PortalTab {
  label: string;
  href: string;
}

export const PORTAL_TABS: readonly PortalTab[] = [
  { label: "Inicio", href: "/" },
  { label: "Mis pedidos", href: "/my-orders" },
  { label: "Carrito", href: "/carrito" },
  { label: "Cuenta", href: "/profile" },
];

export const NEW_ORDER_HREF = "/checkout";

export function safeRedirectTarget(
  raw: string | null | undefined,
  fallback: string,
): string {
  if (raw !== null && raw !== undefined && raw.startsWith("/") && !raw.startsWith("//")) {
    return raw;
  }
  return fallback;
}

export function postLoginTarget(role: UserRole | undefined | null): string {
  if (role === "admin") return "/admin";
  return "/products";
}

export const TENANT_ONBOARDING_HREF = "/onboarding/tenant";
export const PERSONAL_ONBOARDING_HREF = "/onboarding/personal";

export interface PostLoginDeps {
  getTenant: () => Promise<unknown>;
  getMyProfile: () => Promise<{ onboarding_complete: boolean }>;
}

export async function resolvePostLoginRoute(
  role: UserRole | undefined | null,
  target: string,
  deps: PostLoginDeps,
): Promise<string> {
  if (role === "admin" || role === undefined || role === null) return target;
  if (role === "negocio") {
    try {
      await deps.getTenant();
      return target;
    } catch (error) {
      if (isNotFound(error)) return TENANT_ONBOARDING_HREF;
      return target;
    }
  }
  try {
    const profile = await deps.getMyProfile();
    return profile.onboarding_complete ? target : PERSONAL_ONBOARDING_HREF;
  } catch {
    return target;
  }
}

function isNotFound(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    "status" in error &&
    (error as { status: unknown }).status === 404
  );
}
