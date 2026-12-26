"use client";

import { useParams } from "next/navigation";
import { Button, Card, Stack, Text } from "@chakra-ui/react";
import { useRouter } from "next/navigation";
import { ExpectedDetail } from "@/components/arca/ExpectedDetail";

export default function ArcaExpectedDetailPage() {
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
