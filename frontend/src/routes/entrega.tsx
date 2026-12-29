import { Outlet, createFileRoute } from "@tanstack/react-router";

function DeliveryLayout() {
  return <Outlet />;
}

export const Route = createFileRoute("/entrega")({
  head: () => ({
    meta: [
      { title: "Entrega de pedido | Toscana Pastry" },
      { name: "robots", content: "noindex, nofollow" },
    ],
  }),
  component: DeliveryLayout });
