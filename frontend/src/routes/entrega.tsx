import { Outlet, createFileRoute } from "@tanstack/react-router";

function DeliveryLayout() {
  return <Outlet />;
}

export const Route = createFileRoute("/entrega")({ component: DeliveryLayout });
