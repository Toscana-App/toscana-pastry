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
} from "@chakra-ui/react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { ApiError } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { toaster } from "@/lib/toaster";
import {
  transferAccountSchema,
  type TransferAccountInput,
  type TransferAccountValues,
} from "../schema";
import { transferAccountService } from "../service";
import {
  TRANSFER_ACCOUNT_FIELDS,
  type TransferAccountSettings,
} from "../types";

/** Days the "data changed" notice stays visible after a change (S9 default). */
export const RECENT_CHANGE_DAYS = 7;
const DAY_MS = 24 * 60 * 60 * 1000;

const EMPTY: TransferAccountInput = {
  alias: "",
  cbu: "",
  holder_name: "",
  bank_name: "",
  holder_cuit: "",
};

type FieldName = (typeof TRANSFER_ACCOUNT_FIELDS)[number];
type FieldErrors = Partial<Record<FieldName, string>>;

function toInput(account: TransferAccountSettings | null): TransferAccountInput {
  if (!account) return EMPTY;
  return {
    alias: account.alias,
    cbu: account.cbu,
    holder_name: account.holder_name,
    bank_name: account.bank_name,
    holder_cuit: account.holder_cuit,
  };
}

/** Field messages of a 422 from `PUT /admin/transfer-account`. */
/** Pydantic's prefix on the messages of our own validators. */
const VALUE_ERROR_PREFIX = "Value error, ";

/**
 * Spanish text for one 422 item. Our validators already speak Spanish; the
 * generic checks (length, missing field) come in English from Pydantic.
 */
function issueMessage(item: { type?: unknown; msg?: unknown; ctx?: unknown }): string {
  const ctx = (item.ctx ?? {}) as { max_length?: unknown; min_length?: unknown };
  switch (item.type) {
    case "string_too_long":
      return `Máximo ${String(ctx.max_length)} caracteres.`;
    case "string_too_short":
      return ctx.min_length === 1 ? "Completá este dato." : `Mínimo ${String(ctx.min_length)} caracteres.`;
    case "missing":
      return "Completá este dato.";
    case "string_pattern_mismatch":
    case "string_type":
      return "Revisá este dato.";
    default:
      return typeof item.msg === "string" ? item.msg.replace(VALUE_ERROR_PREFIX, "") : "Revisá este dato.";
  }
}

export function parseTransferAccountErrors(payload: unknown): FieldErrors {
  const detail = (payload as { detail?: unknown } | null)?.detail;
  if (!Array.isArray(detail)) return {};
  const errors: FieldErrors = {};
  for (const issue of detail) {
    const item = issue as { loc?: unknown[]; msg?: unknown; type?: unknown; ctx?: unknown };
    const field = Array.isArray(item.loc) ? String(item.loc[item.loc.length - 1]) : "";
    if ((TRANSFER_ACCOUNT_FIELDS as readonly string[]).includes(field)) {
      errors[field as FieldName] = issueMessage(item);
    }
  }
  return errors;
}

/** True while the last change is less than `RECENT_CHANGE_DAYS` old. */
export function changedRecently(updatedAt: string, now: number = Date.now()): boolean {
  const changed = new Date(updatedAt).getTime();
  if (Number.isNaN(changed)) return false;
  return now - changed < RECENT_CHANGE_DAYS * DAY_MS;
}

const FIELD_COPY: Record<FieldName, { label: string; helper?: string; inputMode?: "numeric" }> = {
  alias: { label: "Alias", helper: "De 6 a 20 caracteres: letras, números, punto o guion." },
  cbu: { label: "CBU/CVU", helper: "22 dígitos, con o sin espacios o guiones.", inputMode: "numeric" },
  holder_name: { label: "Titular" },
  bank_name: { label: "Banco" },
  holder_cuit: { label: "CUIT del titular", helper: "11 dígitos, con o sin espacios o guiones.", inputMode: "numeric" },
};

export function TransferAccountSection() {
  const [account, setAccount] = useState<TransferAccountSettings | null>(null);
  const [loadState, setLoadState] = useState<"loading" | "ready" | "error">("loading");
  const [loadKey, setLoadKey] = useState(0);
  const [serverErrors, setServerErrors] = useState<FieldErrors>({});
  const headingId = useId();

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<TransferAccountInput, unknown, TransferAccountValues>({
    resolver: zodResolver(transferAccountSchema),
    defaultValues: EMPTY,
  });

  useEffect(() => {
    let cancelled = false;
    transferAccountService
      .get()
      .then((data) => {
        if (cancelled) return;
        setAccount(data);
        reset(toInput(data));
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

  const onSubmit = async (values: TransferAccountValues) => {
    setServerErrors({});
    try {
      const saved = await transferAccountService.update(values);
      setAccount(saved);
      reset(toInput(saved));
      toaster.create({ title: "Datos para transferencias guardados", type: "success" });
    } catch (error) {
      if (error instanceof ApiError && error.status === 422) {
        const fieldErrors = parseTransferAccountErrors(error.payload);
        setServerErrors(fieldErrors);
        if (Object.keys(fieldErrors).length > 0) return;
      }
      toaster.create({
        title: "No se pudieron guardar los datos para transferencias",
        description: error instanceof Error ? error.message : "Intentá de nuevo.",
        type: "error",
      });
    }
  };

  return (
    <Stack as="section" aria-labelledby={headingId} gap={1}>
      <Heading as="h2" id={headingId} fontSize="lg" fontWeight="semibold">
        Datos para transferencias
      </Heading>
      <Text fontSize="sm" color="fg.muted">
        Los clientes ven estos datos al pagar por transferencia. Mientras no
        estén cargados, la transferencia no aparece en el checkout.
      </Text>

      {loadState === "loading" && (
        <Stack gap={3} mt={4} aria-busy="true" aria-label="Cargando los datos para transferencias">
          {TRANSFER_ACCOUNT_FIELDS.map((field) => (
            <Skeleton key={field} h="64px" />
          ))}
        </Stack>
      )}

      {loadState === "error" && (
        <Alert.Root status="error" mt={4}>
          <Alert.Indicator />
          <Alert.Content>
            <Alert.Description>
              No pudimos cargar los datos para transferencias.
            </Alert.Description>
          </Alert.Content>
          <Button variant="outline" size="sm" alignSelf="center" onClick={retry}>
            Reintentar
          </Button>
        </Alert.Root>
      )}

      {loadState === "ready" && (
        <form onSubmit={handleSubmit(onSubmit)} noValidate>
          <Stack gap={4} mt={4}>
            {account && changedRecently(account.updated_at) && (
              <Alert.Root status="warning">
                <Alert.Indicator />
                <Alert.Content>
                  <Alert.Description>
                    Los datos para transferencias cambiaron el{" "}
                    {formatDateTime(account.updated_at)}
                    {account.updated_by ? ` (${account.updated_by})` : ""}.
                  </Alert.Description>
                </Alert.Content>
              </Alert.Root>
            )}

            <Grid templateColumns={{ base: "1fr", md: "repeat(2, 1fr)" }} gap={5}>
              {TRANSFER_ACCOUNT_FIELDS.map((field) => {
                const copy = FIELD_COPY[field];
                const message = serverErrors[field] ?? errors[field]?.message;
                return (
                  <Field.Root key={field} invalid={!!message}>
                    <Field.Label>{copy.label}</Field.Label>
                    <Input
                      autoComplete="off"
                      inputMode={copy.inputMode}
                      {...register(field, {
                        // A server error belongs to the value that was sent.
                        onChange: () =>
                          setServerErrors((current) => {
                            if (!current[field]) return current;
                            const next = { ...current };
                            delete next[field];
                            return next;
                          }),
                      })}
                    />
                    {copy.helper && !message ? (
                      <Field.HelperText>{copy.helper}</Field.HelperText>
                    ) : null}
                    <Field.ErrorText>{message}</Field.ErrorText>
                  </Field.Root>
                );
              })}
            </Grid>

            <Flex>
              <Button type="submit" colorPalette="brand" loading={isSubmitting}>
                Guardar datos para transferencias
              </Button>
            </Flex>
            {!account && (
              <Text fontSize="sm" color="fg.muted">
                Todavía no cargaste los datos.
              </Text>
            )}
          </Stack>
        </form>
      )}
    </Stack>
  );
}
