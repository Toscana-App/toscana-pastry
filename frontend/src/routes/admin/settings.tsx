import { SettingsPage } from "@/modules/settings/components/SettingsPage";


function AdminSettingsRoute() {
  return <SettingsPage />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/settings")({
  head: () => ({ meta: [{ title: "Configuración · Administración" }] }),
  errorComponent: RouteErrorFallback,
  component: AdminSettingsRoute,
});
