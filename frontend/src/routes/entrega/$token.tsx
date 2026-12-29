import { DeliveryStatusView } from "@/modules/delivery/delivery_status_view";



function DeliveryStatusPage() {
  const { token } = Route.useParams();
  return <DeliveryStatusView token={token} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/entrega/$token")({
  head: () => ({ meta: [{ title: "Estado de tu pedido · Pastelería Toscana" }] }),
  loader: ({ params }) => { if (!params.token) throw redirect({ to: "/" }); return { token: params.token }; },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: DeliveryStatusPage,
});
