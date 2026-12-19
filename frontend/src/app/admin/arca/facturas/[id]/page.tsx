"use client";

import { useParams } from "next/navigation";
import { Button, Card, Stack, Text } from "@chakra-ui/react";
import { useRouter } from "next/navigation";
import { InvoiceDetail } from "@/components/arca/InvoiceDetail";

export default function ArcaInvoiceDetailPage() {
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
