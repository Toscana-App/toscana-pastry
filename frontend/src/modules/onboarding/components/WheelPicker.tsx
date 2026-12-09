"use client";

import { useId, useRef, useState, useSyncExternalStore } from "react";
import { Box, Text } from "@chakra-ui/react";

export const WHEEL_ROW_HEIGHT = 44;
export const WHEEL_VISIBLE_ROWS = 9;

export interface WheelOption {
  value: string | number;
  label: string;
}

interface WheelPickerProps {
  label: string;
  options: WheelOption[];
  value: string | number | null;
  onChange: (value: string | number) => void;
  visibleRows?: number;
}

export function WheelPicker({
  label,
  options,
  value,
  onChange,
  visibleRows = WHEEL_VISIBLE_ROWS,
}: WheelPickerProps) {
  const reduceMotion = useSyncExternalStore(
    (onChange) => {
      if (typeof window === "undefined" || !window.matchMedia) return () => {};
      const query = window.matchMedia("(prefers-reduced-motion: reduce)");
      query.addEventListener("change", onChange);
      return () => query.removeEventListener("change", onChange);
    },
    () =>
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    () => false,
  );
  const [dragOffset, setDragOffset] = useState(0);
  const dragStart = useRef<number | null>(null);
  const listboxId = useId();

  const selectedIndex = value === null ? -1 : options.findIndex((o) => o.value === value);
  const centerIndex = Math.floor(visibleRows / 2);
  const baseIndex = selectedIndex === -1 ? centerIndex : selectedIndex;
  const height = visibleRows * WHEEL_ROW_HEIGHT;

  const handlePointerDown = (event: React.PointerEvent) => {
    dragStart.current = event.clientY;
    (event.target as HTMLElement).setPointerCapture?.(event.pointerId);
  };

  const handlePointerMove = (event: React.PointerEvent) => {
    if (dragStart.current === null) return;
    setDragOffset(event.clientY - dragStart.current);
  };

  const handlePointerUp = () => {
    if (dragStart.current === null) return;
    const rowsMoved = Math.round(-dragOffset / WHEEL_ROW_HEIGHT);
    dragStart.current = null;
    setDragOffset(0);
    if (rowsMoved === 0) return;
    const nextIndex = Math.min(Math.max(baseIndex + rowsMoved, 0), options.length - 1);
    const next = options[nextIndex];
    if (next && next.value !== value) onChange(next.value);
  };

  const rowOpacity = (index: number): string => {
    const distance = Math.abs(index - baseIndex);
    if (distance === 0) return "1";
    if (distance === 1) return "0.45";
    return "0.25";
  };

  return (
    <Box>
      <Text
        as="p"
        fontSize="sm"
        fontWeight="bold"
        color="fg.muted"
        mb="6px"
        id={`${listboxId}-label`}
      >
        {label}
      </Text>
      <Box
        data-testid="wheel-picker"
        height={`${height}px`}
        overflow="hidden"
        position="relative"
        borderRadius="lg"
        borderWidth="1px"
        borderColor="border"
        bg="bg.panel"
        cursor="grab"
        touchAction="none"
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        <Box
          data-testid="wheel-list"
          role="listbox"
          aria-labelledby={`${listboxId}-label`}
          transform={`translateY(${(centerIndex - baseIndex) * WHEEL_ROW_HEIGHT + dragOffset}px)`}
          transition={reduceMotion ? "none" : "transform 200ms ease-out"}
        >
          {options.map((option, index) => {
            const isActive = index === baseIndex && selectedIndex !== -1;
            return (
              <Box
                key={`${option.value}`}
                role="option"
                aria-selected={index === selectedIndex}
                data-active={isActive ? "true" : undefined}
                minHeight={`${WHEEL_ROW_HEIGHT}px`}
                height={`${WHEEL_ROW_HEIGHT}px`}
                display="flex"
                alignItems="center"
                justifyContent="center"
                opacity={isActive ? undefined : rowOpacity(index)}
                color={isActive ? "brand.fg" : "fg"}
                fontWeight={isActive ? "bold" : "normal"}
                cursor="pointer"
                onClick={() => {
                  if (option.value !== value) onChange(option.value);
                }}
              >
                <Text fontSize="md" userSelect="none">
                  {option.label}
                </Text>
              </Box>
            );
          })}
        </Box>
      </Box>
    </Box>
  );
}