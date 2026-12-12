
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

// Fixed, non-routable origin used only to resolve redirect targets. It does not
// depend on `window`, so the check gives the same answer during SSR.
const REDIRECT_BASE = "https://toscana.invalid";
const CONTROL_CHARS = /[\u0000-\u001f\u007f]/;

/**
 * Returns `raw` as a same-origin path (`pathname + search + hash`) or
 * `fallback` when it could leave the site: other origins, schemes such as
 * `javascript:`, `//` and `/\` prefixes, control characters, or dot segments
 * that collapse into `//`.
 */
export function safeRedirectTarget(
  raw: string | null | undefined,
  fallback: string,
): string {
  if (!raw || !raw.startsWith("/") || CONTROL_CHARS.test(raw)) return fallback;
  let parsed: URL;
  try {
    parsed = new URL(raw, REDIRECT_BASE);
  } catch {
    return fallback;
  }
  if (parsed.origin !== REDIRECT_BASE) return fallback;
  if (parsed.pathname.startsWith("//")) return fallback;
  return parsed.pathname + parsed.search + parsed.hash;
}

export function postLoginTarget(role: UserRole | undefined | null): string {
  if (role === "admin") return "/admin";
  return "/products";
}

export const TENANT_ONBOARDING_HREF = "/onboarding/tenant";
export const PERSONAL_ONBOARDING_HREF = "/onboarding/personal";
export const BUSINESS_CHOICE_HREF = "/onboarding/choice";
export const BUSINESS_ONBOARDING_HREF = "/onboarding/business";
export const BUSINESS_STATUS_HREF = "/onboarding/business/status";

export interface PostLoginDeps {
  getTenant: () => Promise<unknown>;
  getMyProfile: () => Promise<{ onboarding_complete: boolean }>;
  getMyBusinessApplication: () => Promise<{ status: string } | null>;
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
    const application = await deps.getMyBusinessApplication();
    if (
      application &&
      (application.status === "pending" || application.status === "rejected")
    ) {
      return BUSINESS_STATUS_HREF;
    }
    if (application && application.status === "approved") return target;
    const profile = await deps.getMyProfile();
    return profile.onboarding_complete ? target : BUSINESS_CHOICE_HREF;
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
