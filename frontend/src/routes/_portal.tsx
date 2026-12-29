import { Outlet, createFileRoute } from "@tanstack/react-router";
import { useEffect } from "react";
import { FullPageSkeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/contexts/AuthContext";
import { useRouter, usePathname } from "@/router/navigation";
import { isPortalRole } from "@/lib/portalRoutes";
import { ConsentBanner } from "@/components/layout/ConsentBanner";
import { PortalFooter } from "@/components/portal/PortalFooter";
import { WhatsAppFloat } from "@/components/portal/WhatsAppFloat";

/**
 * Self-service portal layout (pathless `_portal` group, flat URLs:
 * "/my-orders", "/carrito", "/checkout", "/profile", "/tienda/$id").
 *
 * Role gate (p11 RF-P11-01):
 * - no session → /login with `from` to return after login
 * - admin (or foreign role) → /admin (portal is business/customer only)
 * - business/customer → global navbar + content + footer + WhatsApp float
 */
function PortalLayout() {
  const { user, isAuthenticated, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  const isProfilePage = pathname === "/profile";
  const canAccess = isPortalRole(user?.role) || (isProfilePage && user?.role === "admin");

  useEffect(() => {
    // Once the redirect is in flight the URL is already /login: running again
    // would overwrite `from` with the login page itself.
    if (loading || pathname === "/login") return;
    if (!isAuthenticated) {
      router.replace(`/login?from=${encodeURIComponent(pathname)}`);
    } else if (!canAccess) {
      router.replace("/admin");
    }
  }, [loading, isAuthenticated, canAccess, router, pathname]);

  if (loading || !isAuthenticated || !canAccess) {
    return <FullPageSkeleton />;
  }

  return (
    <>
      <ConsentBanner />
      <Outlet />
      <PortalFooter />
      <WhatsAppFloat />
    </>
  );
}

export const Route = createFileRoute("/_portal")({ component: PortalLayout });
