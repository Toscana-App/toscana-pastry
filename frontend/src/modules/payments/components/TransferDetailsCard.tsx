"use client";

import {
  Box,
  Button,
  Flex,
  FormatNumber,
  Grid,
  Heading,
  Stack,
  Text,
} from "@chakra-ui/react";
import { useEffect, useId, useRef, useState } from "react";
import { formatCbu, formatCuit } from "../format";
import type { TransferAccount } from "../types";
import { copyToClipboard } from "@/services/deliveryService";

/** How long a copy button reads "Copiado" after a successful copy. */
export const COPIED_FEEDBACK_MS = 2000;

function CopyRow({
  label,
  copyLabel,
  announce,
  value,
  display,
  emphasis = false,
}: {
  label: string;
  /** Accessible name of the button, e.g. "Copiar alias". */
  copyLabel?: string;
  /** What the live region says after copying, e.g. "Alias copiado". */
  announce?: string;
  /** Exact text copied to the clipboard. */
  value: string;
  /** What the row shows, when it differs from the copied value. */
  display?: React.ReactNode;
  emphasis?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current);
    },
    [],
  );

  const copy = async () => {
    const ok = await copyToClipboard(value);
    setFailed(!ok);
    setCopied(ok);
    if (timer.current) clearTimeout(timer.current);
    if (ok) {
      timer.current = setTimeout(() => setCopied(false), COPIED_FEEDBACK_MS);
    }
  };

  return (
    <Grid
      templateColumns={{ base: "1fr", md: "8rem 1fr" }}
      columnGap={3}
      rowGap={1}
      alignItems="center"
    >
      <Text as="dt" fontSize="sm" color="fg.muted">
        {label}
      </Text>
      <Box as="dd" minW={0}>
        <Flex align="center" justify="space-between" gap={3}>
          <Text
            as="span"
            fontSize={emphasis ? "2xl" : "md"}
            fontWeight={emphasis ? "bold" : "medium"}
            fontVariantNumeric="tabular-nums"
            overflowWrap="anywhere"
            minW={0}
            userSelect="all"
            translate="no"
          >
            {display ?? value}
          </Text>
          {copyLabel ? (
            <Button
              variant="outline"
              size="md"
              minH="44px"
              minW="44px"
              flexShrink={0}
              // The name follows the visible text (WCAG 2.5.3 label in name).
              aria-label={copied && announce ? announce : copyLabel}
              onClick={copy}
            >
              <svg width={18} height={18} aria-hidden="true" focusable="false">
                <use href={copied ? "#check" : "#copy"} />
              </svg>
              {copied ? "Copiado" : "Copiar"}
            </Button>
          ) : null}
        </Flex>
        {copyLabel ? (
          <Box srOnly aria-live="polite">
            {copied ? announce : ""}
          </Box>
        ) : null}
        {failed ? (
          <Text fontSize="sm" color="fg.error" mt={1} role="alert">
            No pudimos copiar. Mantené apretado el dato para copiarlo.
          </Text>
        ) : null}
      </Box>
    </Grid>
  );
}

function Amount({ value }: { value: string }) {
  return <FormatNumber value={Number(value)} style="currency" currency="ARS" />;
}

/**
 * Where and how much to transfer. One card for the payment step, the order
 * received screen and My orders. `amount` is the backend's money string and is
 * copied unchanged; `concept` is the order code, absent before the order exists.
 */
export function TransferDetailsCard({
  account,
  amount,
  concept,
  headingAs = "h2",
}: {
  account: TransferAccount;
  amount: string;
  concept?: string | null;
  /** Heading level that fits the page around the card. */
  headingAs?: "h2" | "h3";
}) {
  const titleId = useId();
  return (
    <Box
      as="section"
      aria-labelledby={titleId}
      bg="bg.panel"
      borderWidth="1px"
      borderColor="border"
      rounded="lg"
      p={4}
      textAlign="start"
      w="full"
    >
      <Stack gap={4}>
        <Stack gap={1}>
          <Heading as={headingAs} size="md" id={titleId} textWrap="balance">
            Transferí <Amount value={amount} /> a esta cuenta
          </Heading>
          <Text fontSize="sm" color="fg.muted">
            Transferí el monto exacto a esta cuenta y después subí el
            comprobante. Confirmamos tu pedido cuando lo recibimos.
          </Text>
        </Stack>

        <Stack as="dl" gap={3}>
          <CopyRow
            label="Monto a transferir"
            copyLabel="Copiar monto"
            announce="Monto copiado"
            value={amount}
            display={<Amount value={amount} />}
            emphasis
          />
          <CopyRow
            label="Alias"
            copyLabel="Copiar alias"
            announce="Alias copiado"
            value={account.alias}
          />
          <CopyRow
            label="CBU/CVU"
            copyLabel="Copiar CBU"
            announce="CBU copiado"
            value={account.cbu.replace(/\s+/g, "")}
            display={formatCbu(account.cbu)}
          />
          <CopyRow label="Titular" value={account.holder_name} />
          <CopyRow label="Banco" value={account.bank_name} />
          <CopyRow
            label="CUIT del titular"
            value={account.holder_cuit}
            display={formatCuit(account.holder_cuit)}
          />
          {concept ? (
            <CopyRow
              label="Concepto"
              copyLabel="Copiar concepto"
              announce="Concepto copiado"
              value={concept}
            />
          ) : null}
        </Stack>

        <Stack gap={1}>
          {concept ? (
            <Text fontSize="sm">En el concepto, poné {concept}.</Text>
          ) : null}
          <Text fontSize="sm">
            Antes de confirmar en tu banco, revisá que el titular sea{" "}
            {account.holder_name}.
          </Text>
          <Text fontSize="sm" color="fg.muted">
            Toscana nunca te va a pedir por mensaje que transfieras a otra
            cuenta.
          </Text>
        </Stack>
      </Stack>
    </Box>
  );
}
