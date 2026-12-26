"use client";

import { useParams } from "next/navigation";
import { Button, Card, Container, Stack, Text } from "@chakra-ui/react";
import { DocumentDetail } from "@/components/arca/DocumentDetail";
import { useRouter } from "next/navigation";

export default function ArcaDocumentDetailPage() {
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
