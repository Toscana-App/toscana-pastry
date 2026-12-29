import { SettingsPage } from "@/modules/settings/components/SettingsPage";


function AdminSettingsRoute() {
  return <SettingsPage />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/settings")({
  errorComponent: RouteErrorFallback,
  component: AdminSettingsRoute,
});
