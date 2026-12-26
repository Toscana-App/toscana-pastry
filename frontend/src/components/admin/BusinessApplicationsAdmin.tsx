"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Dialog,
  Stack,
  Table,
  Text,
} from "@chakra-ui/react";
import { SkeletonTable } from "@/components/ui/skeleton";
import {
  approveBusinessApplication,
  getAdminBusinessApplications,
  rejectBusinessApplication,
} from "@/lib/api";
import type { BusinessApplicationItem } from "@/lib/api";
import { toaster } from "@/lib/toaster";

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("es-AR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  }).format(date);
}

function BusinessApplicationsAdmin() {
  const [applications, setApplications] = useState<BusinessApplicationItem[]>(
    [],
  );
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [rejectTarget, setRejectTarget] =
    useState<BusinessApplicationItem | null>(null);
  const [rejecting, setRejecting] = useState(false);

  const reload = useCallback(async () => {
    setLoading(true);
    try {
      const res = await getAdminBusinessApplications();
      setApplications(res.applications ?? []);
    } catch {
      // silencioso: la lista queda como estaba
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await getAdminBusinessApplications();
        if (cancelled) return;
        setApplications(res.applications ?? []);
      } catch {
        // silencioso
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const approve = useCallback(
    async (application: BusinessApplicationItem) => {
      if (busyId) return;
      setBusyId(application.id);
      try {
        await approveBusinessApplication(application.id);
        toaster.create({
          title: "Solicitud autorizada",
          description: `${application.first_name} ${application.last_name} ya puede entrar.`,
          type: "success",
        });
        await reload();
      } catch (error) {
        toaster.create({
          title: "¡Ups!",
          description:
            error instanceof Error
              ? error.message
              : "No pudimos autorizar la solicitud.",
          type: "error",
        });
      } finally {
        setBusyId(null);
      }
    },
    [busyId, reload],
  );

  const confirmReject = useCallback(async () => {
    if (!rejectTarget || rejecting) return;
    setRejecting(true);
    try {
      await rejectBusinessApplication(rejectTarget.id);
      toaster.create({
        title: "Solicitud rechazada",
        type: "success",
      });
      setRejectTarget(null);
      await reload();
    } catch (error) {
      toaster.create({
        title: "¡Ups!",
        description:
          error instanceof Error
            ? error.message
            : "No pudimos rechazar la solicitud.",
        type: "error",
      });
    } finally {
      setRejecting(false);
    }
  }, [rejectTarget, rejecting, reload]);

  return (
    <Card.Root>
      <Card.Body>
        <Stack gap={4}>
          <Text fontWeight="semibold">
            Solicitudes de negocio (
            {loading ? "…" : applications.length})
          </Text>

          {loading ? (
            <SkeletonTable
              rows={3}
              cols={["22%", "20%", "10%", "22%", "12%", "14%"]}
            />
          ) : applications.length === 0 ? (
            <Text fontSize="sm" color="fg.muted">
              No hay solicitudes pendientes.
            </Text>
          ) : (
            <Table.ScrollArea rounded="md">
              <Table.Root
                size="sm"
                variant="outline"
                tableLayout="fixed"
                minW="880px"
              >
                <Table.Header>
                  <Table.Row>
                    <Table.ColumnHeader w="15%">
                      Nombre y apellido
                    </Table.ColumnHeader>
                    <Table.ColumnHeader w="19%">Correo</Table.ColumnHeader>
                    <Table.ColumnHeader w="92px">DNI</Table.ColumnHeader>
                    <Table.ColumnHeader>Dirección</Table.ColumnHeader>
                    <Table.ColumnHeader w="11%">Ciudad</Table.ColumnHeader>
                    <Table.ColumnHeader w="104px">Fecha</Table.ColumnHeader>
                    <Table.ColumnHeader w="176px" />
                  </Table.Row>
                </Table.Header>
                <Table.Body>
                  {applications.map((application) => (
                    <Table.Row key={application.id}>
                      <Table.Cell>
                        <Text truncate title={`${application.first_name} ${application.last_name}`} fontWeight="medium">
                          {`${application.first_name} ${application.last_name}`}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Text truncate title={application.email}>
                          {application.email}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Text truncate title={application.dni} fontVariantNumeric="tabular-nums">
                          {application.dni}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Text truncate title={application.street_line_1}>
                          {application.street_line_1}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Text truncate title={application.city}>
                          {application.city}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Text truncate title={formatDate(application.created_at)} fontVariantNumeric="tabular-nums">
                          {formatDate(application.created_at)}
                        </Text>
                      </Table.Cell>
                      <Table.Cell>
                        <Stack direction="row" gap={2} justify="flex-end">
                          <Button
                            size="xs"
                            variant="solid"
                            colorPalette="brand"
                            disabled={busyId !== null}
                            onClick={() => void approve(application)}
                          >
                            Autorizar
                          </Button>
                          <Button
                            size="xs"
                            variant="solid"
                            colorPalette="red"
                            disabled={busyId !== null}
                            onClick={() => setRejectTarget(application)}
                          >
                            Rechazar
                          </Button>
                        </Stack>
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Root>
            </Table.ScrollArea>
          )}
        </Stack>

        <Dialog.Root
          role="alertdialog"
          open={rejectTarget !== null}
          onOpenChange={(details) => {
            if (!details.open) setRejectTarget(null);
          }}
        >
          <Dialog.Backdrop />
          <Dialog.Positioner>
            <Dialog.Content>
              <Dialog.Header>
                <Dialog.Title>
                  {rejectTarget
                    ? `¿Rechazar la solicitud de ${rejectTarget.first_name}?`
                    : "¿Rechazar la solicitud?"}
                </Dialog.Title>
              </Dialog.Header>
              <Dialog.Body>
                <Dialog.Description>
                  El usuario seguirá con acceso de consumidor y podrá
                  volver a enviar una solicitud.
                </Dialog.Description>
              </Dialog.Body>
              <Dialog.Footer>
                <Button
                  variant="outline"
                  disabled={rejecting}
                  onClick={() => setRejectTarget(null)}
                >
                  Cancelar
                </Button>
                <Button
                  variant="solid"
                  colorPalette="red"
                  disabled={rejecting}
                  onClick={() => void confirmReject()}
                >
                  Rechazar
                </Button>
              </Dialog.Footer>
            </Dialog.Content>
          </Dialog.Positioner>
        </Dialog.Root>
      </Card.Body>
    </Card.Root>
  );
}

export default BusinessApplicationsAdmin;