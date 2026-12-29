
import { Emitters } from "@/components/arca/Emitters";

function ArcaEmittersPage() {
  return <Emitters />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/emisores")({
  errorComponent: RouteErrorFallback,
  component: ArcaEmittersPage,
});
