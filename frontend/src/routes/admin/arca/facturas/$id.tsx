
import { useParams } from "@/router/navigation";
import { Button, Card, Stack, Text } from "@chakra-ui/react";
import { useRouter } from "@/router/navigation";
import { InvoiceDetail } from "@/components/arca/InvoiceDetail";

function ArcaInvoiceDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = Number(params?.id);

  if (!Number.isInteger(id) || id <= 0) {
    return (
      <Card.Root>
        <Card.Body>
          <Stack gap={3}>
            <Text color="status.error">ID de factura inválido.</Text>
            <Button size="sm" variant="outline" onClick={() => router.push("/admin/arca/facturas")}>
              ← Facturas
            </Button>
          </Stack>
        </Card.Body>
      </Card.Root>
    );
  }

  return <InvoiceDetail invoiceId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/admin/arca/facturas/$id")({
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/admin/arca/facturas" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: ArcaInvoiceDetailPage,
});
