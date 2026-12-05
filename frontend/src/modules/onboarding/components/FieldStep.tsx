"use client";

import { useId } from "react";
import { Box, Field, Input } from "@chakra-ui/react";

interface FieldStepProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  error?: string | null;
  placeholder?: string;
  helperText?: string;
  type?: string;
  inputMode?: "text" | "numeric" | "tel" | "email" | "url";
  maxLength?: number;
  optional?: boolean;
  autoComplete?: string;
}

export function FieldStep({
  label,
  value,
  onChange,
  error,
  placeholder,
  helperText,
  type = "text",
  inputMode,
  maxLength,
  optional = false,
  autoComplete = "off",
}: FieldStepProps) {
  const errorId = useId();
  const helperId = useId();
  const describedBy = [error ? errorId : null, helperText ? helperId : null]
    .filter(Boolean)
    .join(" ");

  return (
    <Field.Root w="100%">
      <Field.Label>
        {label}
        {optional ? (
          <Box as="span" color="fg.muted" fontWeight="normal" ms="6px">
            (opcional)
          </Box>
        ) : null}
      </Field.Label>
      <Input
        h="44px"
        borderRadius="sm"
        type={type}
        inputMode={inputMode}
        maxLength={maxLength}
        autoComplete={autoComplete}
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        data-testid="field-step-input"
      />
      {helperText && !error ? (
        <Field.HelperText id={helperId}>{helperText}</Field.HelperText>
      ) : null}
      {error ? (
        <Box
          id={errorId}
          role="alert"
          aria-live="polite"
          color="fg.error"
          fontSize="sm"
          data-testid="field-step-error"
        >
          {error}
        </Box>
      ) : null}
    </Field.Root>
  );
}
