
import { Emitters } from "@/components/arca/Emitters";

function ArcaEmittersPage() {
  return <Emitters />;
}


import { createFileRoute } from "@tanstack/react-router";
import { RouteErrorFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca/emisores")({
  errorComponent: RouteErrorFallback,
  component: ArcaEmittersPage,
});
