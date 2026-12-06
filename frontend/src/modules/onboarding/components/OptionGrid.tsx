"use client";

import { useCallback, useRef } from "react";
import { SimpleGrid } from "@chakra-ui/react";
import { motion, useReducedMotion } from "framer-motion";
import { OptionCard } from "./OptionCard";

export interface OptionItem {
  value: string;
  label: string;
}

interface OptionGridProps {
  options: OptionItem[];
  value: string | string[] | null;
  onChange: (value: string) => void;
  multiple?: boolean;
  ariaLabel: string;
  columns?: { base?: number; sm?: number };
}

export function OptionGrid({
  options,
  value,
  onChange,
  multiple = false,
  ariaLabel,
  columns = { base: 1, sm: 2 },
}: OptionGridProps) {
  const reduceMotion = useReducedMotion();
  const cardRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const selectedIndex = multiple
    ? -1
    : options.findIndex((option) => option.value === value);

  const focusCard = useCallback((index: number) => {
    const card = cardRefs.current[index];
    if (card) card.focus();
  }, []);

  const handleKeyDown = useCallback(
    (event: React.KeyboardEvent, index: number) => {
      if (multiple) return;
      const last = options.length - 1;
      let next: number | null = null;
      if (event.key === "ArrowDown" || event.key === "ArrowRight") {
        next = index === last ? 0 : index + 1;
      } else if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
        next = index === 0 ? last : index - 1;
      } else if (event.key === "Home") {
        next = 0;
      } else if (event.key === "End") {
        next = last;
      }
      if (next === null) return;
      event.preventDefault();
      onChange(options[next].value);
      focusCard(next);
    },
    [multiple, options, onChange, focusCard],
  );

  const isSelected = (optionValue: string): boolean => {
    if (multiple) return Array.isArray(value) && value.includes(optionValue);
    return optionValue === value;
  };

  return (
    <SimpleGrid
      role={multiple ? "group" : "radiogroup"}
      aria-label={ariaLabel}
      columns={columns}
      gap="10px"
      w="100%"
    >
      {options.map((option, index) => (
        <motion.div
          key={option.value}
          initial={reduceMotion ? false : { opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{
            duration: 0.18,
            ease: "easeOut",
            delay: reduceMotion ? 0 : index * 0.04,
          }}
        >
          <div onKeyDown={(event) => handleKeyDown(event, index)}>
            <OptionCard
              ref={(node: HTMLButtonElement | null) => {
                cardRefs.current[index] = node;
              }}
              selected={isSelected(option.value)}
              role={multiple ? "checkbox" : "radio"}
              tabIndex={
                !multiple && selectedIndex !== -1 && selectedIndex !== index
                  ? -1
                  : 0
              }
              onSelect={() => onChange(option.value)}
            >
              {option.label}
            </OptionCard>
          </div>
        </motion.div>
      ))}
    </SimpleGrid>
  );
}
