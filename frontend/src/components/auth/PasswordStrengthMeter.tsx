"use client";

import { useEffect, useMemo, useState } from "react";
import { Box, HStack, Text, VStack } from "@chakra-ui/react";

import {
  MIN_CLIENT_SCORE,
  checkPasswordStrength,
} from "@/lib/zxcvbn";

const SCORE_LABELS = ["Muy débil", "Débil", "Regular", "Buena", "Fuerte"];
const SCORE_COLORS = ["red.500", "orange.500", "yellow.500", "green.500", "green.500"];

const DEBOUNCE_MS = 300;
const MAX_SUGGESTIONS = 2;

/**
 * Meter de fortaleza de contraseña con recomendaciones interactivas en vivo
 * (zxcvbn, feedback en español). Spec: odd/tasks/password-strength-zxcvbn.md.
 *
 * - Se muestra recién con el primer carácter (no antes).
 * - Checks debounced 300 ms mientras se tipea.
 * - `identity` = datos propios del usuario (email, nombre) que penalizan
 *   contraseñas derivadas de ellos.
 */
export default function PasswordStrengthMeter({
  value,
  identity = [],
}: {
  value: string;
  identity?: string[];
}) {
  const [debounced, setDebounced] = useState(value);

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [value]);

  const result = useMemo(
    () =>
      debounced.length > 0
        ? checkPasswordStrength(debounced, identity)
        : null,
    [debounced, identity],
  );

  if (result === null) return null;

  return (
    <VStack align="stretch" gap={2} width="full">
      <HStack width="full" gap={2}>
        <HStack
          gap={1}
          role="progressbar"
          aria-valuenow={result.score}
          aria-valuemin={0}
          aria-valuemax={4}
          aria-label="Fortaleza de la contraseña"
          data-testid="strength-segments"
        >
          {SCORE_COLORS.map((color, index) => (
            <Box
              key={index}
              height="4px"
              flex="1"
              borderRadius="full"
              bg={index <= result.score ? color : "border.muted"}
              data-segment={index}
            />
          ))}
        </HStack>
        <Text
          fontSize="xs"
          color={SCORE_COLORS[result.score]}
          fontWeight="medium"
          data-testid="strength-label"
          whiteSpace="nowrap"
        >
          {SCORE_LABELS[result.score]}
        </Text>
      </HStack>
      <Box aria-live="polite" data-testid="strength-feedback">
        {result.warning ? (
          <Text fontSize="xs" color="fg.muted">
            {result.warning}
          </Text>
        ) : null}
        {result.suggestions.slice(0, MAX_SUGGESTIONS).map((suggestion) => (
          <Text key={suggestion} fontSize="xs" color="fg.muted">
            {suggestion}
          </Text>
        ))}
      </Box>
      {result.score >= MIN_CLIENT_SCORE ? (
        <Text fontSize="xs" color="green.600" data-testid="strength-ok">
          Contraseña aceptable para crear la cuenta.
        </Text>
      ) : null}
    </VStack>
  );
}
