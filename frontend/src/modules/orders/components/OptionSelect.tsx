"use client";

import { chakra } from "@chakra-ui/react";

const StyledOptionSelect = chakra("select", {
  base: {
    width: "100%",
    height: "2.5rem",
    paddingInline: "0.75rem",
    borderRadius: "md",
    borderWidth: "1px",
    borderColor: "border",
    background: "transparent",
    fontSize: "sm",
    outline: "none",
    color: "fg",
    "& option": { bg: "bg", color: "fg" },
    _focusVisible: {
      borderColor: "brand.solid",
      boxShadow: "0 0 0 1px var(--chakra-colors-brand-focus-ring)",
    },
    _disabled: { opacity: 0.6, cursor: "not-allowed" },
  },
});

export interface OptionSelectProps {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
  "aria-label": string;
  options: Array<{ value: string; label: string }>;
  disabled?: boolean;
  invalid?: boolean;
}

/** Native select: keyboard and screen-reader friendly without extra wiring. */
export function OptionSelect({
  value,
  onChange,
  placeholder,
  "aria-label": label,
  options,
  disabled,
  invalid,
}: OptionSelectProps) {
  return (
    <StyledOptionSelect
      value={value}
      onChange={(e: React.ChangeEvent<HTMLSelectElement>) => onChange(e.target.value)}
      aria-label={label}
      aria-invalid={invalid || undefined}
      disabled={disabled}
    >
      <option value="">{placeholder}</option>
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </StyledOptionSelect>
  );
}
