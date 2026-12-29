
import { useCallback, useEffect, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Flex,
  Grid,
  Heading,
  Link,
  Stack,
  Text,
} from "@chakra-ui/react";
import { Link as NextLink } from "@/router/navigation";
import { arcaService } from "@/modules/arca/service";
import type { ArcaHealthResponse, ArcaStatsSummary } from "@/modules/arca/types";

const fmtInt = new Intl.NumberFormat("es-AR");
const fmtMoney = new Intl.NumberFormat("es-AR", {
  style: "currency",
  currency: "ARS",
});

const SECTIONS = [
  {
    href: "/admin/arca/documentos",
    title: "Documentos",
    desc: "Carga de PDF e imágenes, procesado OCR y código QR.",
  },
  {
    href: "/admin/arca/facturas",
    title: "Facturas",
    desc: "Comprobantes procesados, edición, líneas impositivas y export Excel.",
  },
  {
    href: "/admin/arca/esperadas",
    title: "Facturas esperadas",
    desc: "Entradas de ARCA, import Excel, grupos de balance y match.",
  },
  {
    href: "/admin/arca/reconciliacion",
    title: "Reconciliación",
    desc: "Consistencia de campos y desglose impositivo de ARCA.",
  },
  {
    href: "/admin/arca/emisores",
    title: "Emisores",
    desc: "Contactos de comprobantes y categorías.",
  },
] as const;

type Health =
  | { state: "loading" }
  | { state: "up"; data: ArcaHealthResponse; stats: ArcaStatsSummary | null }
  | { state: "down" };

function StatusBanner({ health }: { health: Health }) {
  if (health.state === "loading") {
    return (
      <Box
        borderStyle="solid"
        borderWidth={1}
        borderColor="border"
        rounded="md"
        px={4}
        py={3}
      >
        <Text color="fg.muted">Verificando el servicio de documentos ARCA…</Text>
      </Box>
    );
  }

  if (health.state === "down") {
    return (
      <Box
        borderStyle="solid"
        borderWidth={1}
        borderColor="red.fg"
        rounded="md"
        px={4}
        py={3}
        role="status"
      >
        <Stack gap={1}>
          <Text fontWeight="bold" color="red.fg">
            Servicio de documentos ARCA no disponible
          </Text>
          <Text fontSize="sm" color="fg.muted">
            El contenedor arca-processor no responde. Verificá que esté en
            ejecución y que el backend tenga configuradas ARCA_PROCESSOR_URL y
            ARCA_API_TOKEN.
          </Text>
        </Stack>
      </Box>
    );
  }

  return (
    <Box
      borderStyle="solid"
      borderWidth={1}
      borderColor="border"
      rounded="md"
      px={4}
      py={3}
      role="status"
    >
      <Flex align="center" gap={3} wrap="wrap">
        <Badge colorPalette="green" variant="subtle">
          Operativo
        </Badge>
        <Text fontSize="sm" color="fg.muted" fontVariantNumeric="tabular-nums">
          v{health.data.version} · {health.data.backend}
        </Text>
      </Flex>
    </Box>
  );
}

function StatsRow({ stats }: { stats: ArcaStatsSummary | null }) {
  if (!stats) return null;
  const items = [
    { label: "Facturas", value: fmtInt.format(stats.totals.count) },
    { label: "Valor total", value: fmtMoney.format(stats.totals.total) },
    {
      label: "IVA recuperable",
      value: fmtMoney.format(stats.totals.vatRecoverableTotal),
    },
  ];
  return (
    <Grid templateColumns={{ base: "1fr", md: "repeat(3, 1fr)" }} gap={4}>
      {items.map((item) => (
        <Box
          key={item.label}
          borderStyle="solid"
          borderWidth={1}
          borderColor="border.muted"
          rounded="md"
          px={4}
          py={3}
        >
          <Text fontSize="sm" color="fg.muted">
            {item.label}
          </Text>
          <Text
            fontWeight="bold"
            fontSize="lg"
            textAlign="right"
            fontVariantNumeric="tabular-nums"
          >
            {item.value}
          </Text>
        </Box>
      ))}
    </Grid>
  );
}

function SectionList() {
  return (
    <Box
      borderStyle="solid"
      borderWidth={1}
      borderColor="border"
      rounded="md"
      overflow="hidden"
    >
      {SECTIONS.map((section, index) => (
        <Link asChild key={section.href}>
          <NextLink href={section.href}>
            <Flex
              px={4}
              py={3}
              align="center"
              justify="space-between"
              gap={4}
              transition="background 120ms"
              borderTopWidth={index === 0 ? 0 : 1}
              borderTopColor="border.muted"
              _hover={{ bg: "bg.subtle" }}
              _focusVisible={{
                outline: "2px solid",
                outlineColor: "brand.focusRing",
                outlineOffset: "-2px",
              }}
            >
              <Stack gap={1} minW={0}>
                <Text fontWeight="bold" color="brand.fg">
                  {section.title}
                </Text>
                <Text fontSize="sm" color="fg.muted" lineClamp={1}>
                  {section.desc}
                </Text>
              </Stack>
              <Text aria-hidden="true" color="fg.muted">
                →
              </Text>
            </Flex>
          </NextLink>
        </Link>
      ))}
    </Box>
  );
}

function ArcaHubPage() {
  const [health, setHealth] = useState<Health>({ state: "loading" });

  const check = useCallback(async () => {
    setHealth({ state: "loading" });
    try {
      const data = await arcaService.health();
      let stats: ArcaStatsSummary | null = null;
      try {
        stats = await arcaService.statsSummary();
      } catch {
        /* las stats son opcionales para el hub */
      }
      setHealth({ state: "up", data, stats });
    } catch {
      setHealth({ state: "down" });
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- check de disponibilidad inicial
    void check();
  }, [check]);

  return (
    <Flex direction="column" gap={6}>
      <Stack gap={2}>
        <Heading as="h1" fontSize="2xl" textWrap="balance">
          Documentos ARCA
        </Heading>
        <Text color="fg.muted" fontSize="sm">
          Gestión de comprobantes: carga de PDF e imágenes, OCR, datos de ARCA,
          facturas esperadas y reconciliación.
        </Text>
      </Stack>
      <StatusBanner health={health} />
      {health.state === "up" && <StatsRow stats={health.stats} />}
      <SectionList />
      {health.state === "down" && (
        <Button
          variant="outline"
          size="sm"
          alignSelf="start"
          onClick={() => void check()}
        >
          Reintentar conexión
        </Button>
      )}
    </Flex>
  );
}


import { createFileRoute, redirect } from "@tanstack/react-router";
import { RouteErrorFallback, RoutePendingFallback } from "@/router/routeFallbacks";

export const Route = createFileRoute("/admin/arca")({
  errorComponent: RouteErrorFallback,
  component: ArcaHubPage,
});
