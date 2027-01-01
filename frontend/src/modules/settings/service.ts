import { apiFetch } from "@/lib/api";
import { pesosToCents } from "@/lib/format";
import type {
  BusinessSettings,
  OrderWindow,
  OrderWindowUpdate,
  SettingsFormValues,
  StorefrontSettings,
  TransferAccountSettings,
  TransferAccountUpdate,
} from "./types";

const BASE = "/tenant/settings";
const WINDOW_BASE = "/tenant/order-window";
const TRANSFER_ACCOUNT_BASE = "/admin/transfer-account";
const STOREFRONT_BASE = "/admin/storefront-settings";

export const settingsService = {
  get(): Promise<BusinessSettings> {
    return apiFetch<BusinessSettings>(BASE);
  },

  update(values: SettingsFormValues): Promise<BusinessSettings> {
    return apiFetch<BusinessSettings>(BASE, {
      method: "PUT",
      body: JSON.stringify({
        ...values,
        hourly_rate: pesosToCents(values.hourly_rate),
        round_step: pesosToCents(values.round_step),
        margin_pct: String(values.margin_pct),
        gas_pct: String(values.gas_pct),
        waste_pct: String(values.waste_pct),
        urgent_surcharge_pct: String(values.urgent_surcharge_pct),
        consumer_markup_pct: String(values.consumer_markup_pct),
      }),
    });
  },
};

export const orderWindowService = {
  get(): Promise<OrderWindow> {
    return apiFetch<OrderWindow>(WINDOW_BASE);
  },

  update(payload: OrderWindowUpdate): Promise<OrderWindow> {
    return apiFetch<OrderWindow>(WINDOW_BASE, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },
};

export const transferAccountService = {
  /** `null` while the admin has not loaded the account. */
  get(): Promise<TransferAccountSettings | null> {
    return apiFetch<TransferAccountSettings | null>(TRANSFER_ACCOUNT_BASE);
  },

  update(payload: TransferAccountUpdate): Promise<TransferAccountSettings> {
    return apiFetch<TransferAccountSettings>(TRANSFER_ACCOUNT_BASE, {
      method: "PUT",
      body: JSON.stringify({
        alias: payload.alias,
        cbu: payload.cbu,
        holder_name: payload.holder_name,
        bank_name: payload.bank_name,
        holder_cuit: payload.holder_cuit,
      }),
    });
  },
};

export const storefrontSettingsService = {
  /** `null` while the admin has not loaded the pickup data. */
  get(): Promise<StorefrontSettings | null> {
    return apiFetch<StorefrontSettings | null>(STOREFRONT_BASE);
  },

  update(payload: StorefrontSettings): Promise<StorefrontSettings> {
    return apiFetch<StorefrontSettings>(STOREFRONT_BASE, {
      method: "PUT",
      body: JSON.stringify({
        pickup_address: payload.pickup_address,
        pickup_hours: payload.pickup_hours,
        ...(payload.allergen_notice !== undefined
          ? { allergen_notice: payload.allergen_notice }
          : {}),
      }),
    });
  },
};
