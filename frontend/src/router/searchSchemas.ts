import { z } from "zod";
import { HIDE_PARAM_MAX } from "@/modules/allergens/allergens";

/** Shareable UI state kept in the URL. Zod v4 schemas are Standard Schema,
 * so TanStack Router accepts them directly as `validateSearch`. */
export const catalogSearchSchema = z
  .object({
    q: z.string().max(120).optional(),
    // Allergens to hide (US-RES-01); unknown slugs are ignored by the catalog.
    ocultar: z.string().max(HIDE_PARAM_MAX).optional().catch(undefined),
  })
  .catch({});

export const authFromSearchSchema = z.object({ from: z.string().optional() }).catch({});

export const recoverySearchSchema = z
  .object({ token: z.string().optional() })
  .catch({});

export type CatalogSearch = z.infer<typeof catalogSearchSchema>;
export type AuthFromSearch = z.infer<typeof authFromSearchSchema>;
export type RecoverySearch = z.infer<typeof recoverySearchSchema>;
