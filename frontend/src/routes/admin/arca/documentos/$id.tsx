
import { useParams } from "@/router/navigation";
import { Button, Card, Container, Stack, Text } from "@chakra-ui/react";
import { DocumentDetail } from "@/components/arca/DocumentDetail";
import { useRouter } from "@/router/navigation";

function ArcaDocumentDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const id = Number(params?.id);

  if (!Number.isInteger(id) || id <= 0) {
    return (
      <Container maxW="6xl" py={6}>
        <Card.Root>
          <Card.Body>
            <Stack gap={3}>
              <Text color="status.error">ID de documento inválido.</Text>
              <Button size="sm" variant="outline" onClick={() => router.push("/admin/arca/documentos")}>
                ← Documentos
              </Button>
            </Stack>
          </Card.Body>
        </Card.Root>
      </Container>
    );
  }

  return <DocumentDetail fileId={id} />;
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";
import { z } from "zod";

export const Route = createFileRoute("/admin/arca/documentos/$id")({
  loader: ({ params }) => {
    const parsed = z.string().refine((v) => Number.isInteger(Number(v)) && Number(v) > 0, "invalid id").safeParse(params.id);
    if (!parsed.success) throw redirect({ to: "/admin/arca/documentos" });
    return { id: parsed.data };
  },
  pendingComponent: RoutePendingFallback,
  errorComponent: RouteErrorFallback,
  component: ArcaDocumentDetailPage,
});
