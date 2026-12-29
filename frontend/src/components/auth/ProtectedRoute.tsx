"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "@/router/navigation";
import { FullPageSkeleton } from "@/components/ui/skeleton";

import { useAuth } from "@/contexts/AuthContext";
import type { UserRole } from "@/types/auth";

interface ProtectedRouteProps {
  children: React.ReactNode;
  requiredRole?: UserRole;
}

export function ProtectedRoute({ children, requiredRole }: ProtectedRouteProps) {
  const { user, isAuthenticated, loading } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  const lacksRole = Boolean(requiredRole) && user?.role !== requiredRole;

  useEffect(() => {
    // While the redirect is in flight the URL is already /login: running again
    // would overwrite `from` with the login page itself.
    if (loading || pathname === "/login") return;

    if (!isAuthenticated) {
      router.replace(`/login?from=${encodeURIComponent(pathname)}`);
    } else if (lacksRole) {
      router.replace("/unauthorized");
    }
  }, [isAuthenticated, loading, lacksRole, router, pathname]);

  if (loading || !isAuthenticated || lacksRole) {
    return <FullPageSkeleton />;
  }

  return <>{children}</>;
}
