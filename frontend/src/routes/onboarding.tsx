import { Outlet, createFileRoute } from "@tanstack/react-router";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { RouteErrorFallback } from "@/router/routeFallbacks";

function OnboardingLayout() {
  return (
    <ProtectedRoute>
      <Outlet />
    </ProtectedRoute>
  );
}

export const Route = createFileRoute("/onboarding")({
  errorComponent: RouteErrorFallback,
  component: OnboardingLayout,
});
