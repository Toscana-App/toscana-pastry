"use client";

import type { ReactNode, Ref } from "react";
import { Box } from "@chakra-ui/react";
import { CheckIcon } from "../icons";

interface OptionCardProps {
  selected: boolean;
  onSelect: () => void;
  children: ReactNode;
  role?: "radio" | "checkbox";
  tabIndex?: number;
  ref?: Ref<HTMLButtonElement>;
}

export function OptionCard({
  selected,
  onSelect,
  children,
  role = "radio",
  tabIndex = 0,
  ref,
}: OptionCardProps) {
  return (
    <Box
      ref={ref}
      as="button"
      role={role}
      aria-checked={selected}
      tabIndex={tabIndex}
      onClick={onSelect}
      data-testid="option-card"
      data-selected={selected ? "true" : "false"}
      position="relative"
      w="100%"
      minH="44px"
      borderRadius="lg"
      borderWidth="1px"
      borderColor={selected ? "brand.solid" : "border"}
      bg={selected ? "brand.subtle" : "bg.panel"}
      px="16px"
      py="12px"
      pl="48px"
      textAlign="left"
      cursor="pointer"
      transition="transform 150ms ease-out, border-color 150ms ease-out, background-color 150ms ease-out"
      _hover={{
        borderColor: selected ? "brand.solid" : "border.emphasized",
        transform: "translateY(-2px)",
      }}
      _focusVisible={{ outline: "2px solid", outlineColor: "brand.focusRing" }}
      _motionReduce={{ transform: "none", transition: "none" }}
    >
      {selected ? (
        <Box
          data-testid="option-check"
          position="absolute"
          top="12px"
          left="16px"
          w="20px"
          h="20px"
          borderRadius="full"
          bg="brand.solid"
          display="flex"
          alignItems="center"
          justifyContent="center"
          aria-hidden="true"
        >
          <CheckIcon boxSize="12px" color="white" />
        </Box>
      ) : null}
      {children}
    </Box>
  );
}
