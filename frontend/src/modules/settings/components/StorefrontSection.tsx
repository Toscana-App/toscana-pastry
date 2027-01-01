"use client";

import { useCallback, useEffect, useId, useState } from "react";
import {
  Alert,
  Button,
  Field,
  Flex,
  Grid,
  Heading,
  Input,
  Skeleton,
  Stack,
  Text,
  Textarea,
} from "@chakra-ui/react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { ApiError } from "@/lib/api";
import { toaster } from "@/lib/toaster";
import { DEFAULT_ALLERGEN_NOTICE } from "@/modules/allergens/allergens";
import { storefrontSettingsSchema, type StorefrontSettingsValues } from "../schema";
import { storefrontSettingsService } from "../service";
import type { StorefrontSettings } from "../types";

const FIELDS = ["pickup_address", "pickup_hours", "allergen_notice"] as const;
const PICKUP_FIELDS = ["pickup_address", "pickup_hours"] as const;
type FieldName = (typeof FIELDS)[number];
type FieldErrors = Partial<Record<FieldName, string>>;

const EMPTY: StorefrontSettingsValues = {
  pickup_address: "",
  pickup_hours: "",
  allergen_notice: DEFAULT_ALLERGEN_NOTICE,
};

/** Only the form fields: the response also carries `updated_at` and `updated_by`. */
function toValues(data: StorefrontSettings | null): StorefrontSettingsValues {
  if (!data) return EMPTY;
  return {
    pickup_address: data.pickup_address,
    pickup_hours: data.pickup_hours,
    allergen_notice: data.allergen_notice?.trim() ? data.allergen_notice : DEFAULT_ALLERGEN_NOTICE,
  };
}

const FIELD_COPY: Record<FieldName, { label: string; helper: string }> = {
  pickup_address: {
    label: "Dirección de retiro",
    helper: "Se muestra como: Retirá tu pedido en {dirección}, {horario}.",
  },
  pickup_hours: { label: "Horario de retiro", helper: "Por ejemplo: de lunes a viernes de 9 a 18" },
  allergen_notice: {
    label: "Aviso de alérgenos",
    helper: "Se muestra debajo de los filtros de la tienda y en el detalle de cada producto.",
  },
};

/** Field messages of a 422 from `PUT /admin/storefront-settings`. */
export function parseStorefrontErrors(payload: unknown): FieldErrors {
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (!Array.isArray(detail)) return {};
  const errors: FieldErrors = {};
  for (const issue of detail) {
    const item = issue as { loc?: unknown[]; msg?: unknown };
    const field = Array.isArray(item.loc) ? String(item.loc[item.loc.length - 1]) : "";
    if ((FIELDS as readonly string[]).includes(field) && typeof item.msg === "string") {
      errors[field as FieldName] = item.msg;
    }
  }
  return errors;
}

export function StorefrontSection() {
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [loadKey, setLoadKey] = useState(0);
  const [serverErrors, setServerErrors] = useState<FieldErrors>({});
  const headingId = useId();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<StorefrontSettingsValues>({
    resolver: zodResolver(storefrontSettingsSchema),
    defaultValues: EMPTY,
  });

  useEffect(() => {
    let cancelled = false;
    storefrontSettingsService
      .get()
      .then((data) => {
        if (cancelled) return;
        reset(toValues(data));
        setLoadState("ready");
      })
      .catch(() => {
        if (!cancelled) setLoadState("error");
      });
    return () => {
      cancelled = true;
    };
  }, [loadKey, reset]);

  const retry = useCallback(() => {
    setLoadState("loading");
    setLoadKey((key) => key + 1);
  }, []);

  const onSubmit = async (values: StorefrontSettingsValues) => {
    setServerErrors({});
    try {
      reset(toValues(await storefrontSettingsService.update(values)));
      toaster.create({ title: "Datos del local guardados", type: "success" });
    } catch (error) {
      if (error instanceof ApiError && error.status === 422) {
        const fieldErrors = parseStorefrontErrors(error.payload);
        setServerErrors(fieldErrors);
        if (Object.keys(fieldErrors).length > 0) return;
      }
      toaster.create({
        title: "No se pudieron guardar los datos del local",
        description: error instanceof Error ? error.message : "Intentá de nuevo.",
        type: "error",
      });
    }
  };

  return (
    <Stack as="section" aria-labelledby={headingId} gap={1}>
      <Heading as="h2" id={headingId} fontSize="lg" fontWeight="semibold">
        Retiro en el local
      </Heading>
      <Text fontSize="sm" color="fg.muted">
        Los clientes que eligen retiro ven esta dirección y este horario en el
        checkout. Sin estos datos leen &quot;Te pasamos la dirección por WhatsApp.&quot;
      </Text>

      {loadState === "loading" && (
        <Stack gap={3} mt={4} aria-busy="true" aria-label="Cargando los datos del local">
          {FIELDS.map((field) => (
            <Skeleton key={field} h="64px" />
          ))}
        </Stack>
      )}

      {loadState === "error" && (
        <Alert.Root status="error" mt={4}>
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>No pudimos cargar los datos del local.</Alert.Description>
          </Alert.Content>
          <Button variant="outline" size="sm" alignSelf="center" onClick={retry}>
            Reintentar
          </Button>
        </Alert.Root>
      )}

      {loadState === "ready" && (
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <Stack gap={4} mt={4}>
            <Grid templateColumns={{ base: "1fr", md: "repeat(2, 1fr)" }} gap={5}>
              {PICKUP_FIELDS.map((field) => {
                const message = serverErrors[field] ?? errors[field]?.message;
                return (
                  <Field.Root key={field} invalid={!!message} required>
                    <Field.Label>
                      {FIELD_COPY[field].label}
                      <Field.RequiredIndicator />
                    </Field.Label>
                    <Input autoComplete="off" {...register(field)} />
                    {message ? null : <Field.HelperText>{FIELD_COPY[field].helper}</Field.HelperText>}
                    <Field.ErrorText>{message}</Field.ErrorText>
                  </Field.Root>
                );
              })}
            </Grid>
            {(() => {
              const message = serverErrors.allergen_notice ?? errors.allergen_notice?.message;
              return (
                <Field.Root invalid={!!message} required>
                  <Field.Label>
                    {FIELD_COPY.allergen_notice.label}
                    <Field.RequiredIndicator />
                  </Field.Label>
                  <Textarea autoComplete="off" rows={3} {...register("allergen_notice")} />
                  {message ? null : (
                    <Field.HelperText>{FIELD_COPY.allergen_notice.helper}</Field.HelperText>
                  )}
                  <Field.ErrorText>{message}</Field.ErrorText>
                </Field.Root>
              );
            })()}
            <Flex>
              <Button type="submit" colorPalette="brand" loading={isSubmitting}>
                Guardar datos del local
              </Button>
            </Flex>
          </Stack>
        </form>
      )}
    </Stack>
  );
}
