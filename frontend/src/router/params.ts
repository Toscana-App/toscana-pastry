import { z } from "zod";

/** Numeric id guard for detail/edit routes: rejects non-integers and <= 0. */
export function numericIdParam(name: string): z.ZodType<string> {
  return z
    .string()
    .refine((value) => Number.isInteger(Number(value)) && Number(value) > 0, {
      message: `Invalid ${name} id`,
    });
}
