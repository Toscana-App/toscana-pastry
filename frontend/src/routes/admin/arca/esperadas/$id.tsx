
import { useParams } from "@/router/navigation";
import { Button, Card, Stack, Text } from "@chakra-ui/react";
import { useRouter } from "@/router/navigation";
import { ExpectedDetail } from "@/components/arca/ExpectedDetail";

function ArcaExpectedDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = Number(params?.id);

  if (!Number.isInteger(id) || id <= 0) {
    return (
      <Card.Root>
        <Card.Body>
          <Stack gap={3}>
            <Text color="status.error">ID de esperada inválido.</Text>
            <Button size="sm" variant="outline" onClick={() => router.push("/admin/arca/esperadas")}>
              ← Esperadas
            </Button>
          </Stack>
        </Card.Body>
      </Card.Root>
    );
  }

  return <ExpectedDetail expectedId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/admin/arca/esperadas/$id")({
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/admin/arca/esperadas" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: ArcaExpectedDetailPage,
});
