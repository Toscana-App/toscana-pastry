import type { NextConfig } from "next";

type ImagesConfig = NonNullable<NextConfig["images"]>;

export interface ImageConfigEnv {
  NEXT_PUBLIC_MEDIA_BASE_URL?: string;
  NEXT_IMAGES_ALLOW_LOCAL_IP?: string;
  NODE_ENV?: string;
}

/** Same default as the backend's MEDIA_PUBLIC_BASE_URL in development. */
export const DEFAULT_MEDIA_BASE_URL = "http://localhost:8000/media";

/** Product image keys are content-versioned, so cached variants never go stale. */
export const IMAGE_CACHE_TTL_SECONDS = 30 * 24 * 60 * 60;

const PRODUCTS_PATH = "/products/**";
const LOCAL_IP_OPT_IN = "1";

function mediaRemotePattern(baseUrl: string) {
  const url = new URL(baseUrl);
  const protocol = url.protocol.replace(":", "");
  if (protocol !== "http" && protocol !== "https") {
    throw new Error(
      `NEXT_PUBLIC_MEDIA_BASE_URL must use http or https, got "${url.protocol}"`,
    );
  }
  const basePath = url.pathname.replace(/\/+$/, "");
  return {
    protocol,
    hostname: url.hostname,
    // Empty port and search are exact matches; omitting them would allow any.
    port: url.port,
    pathname: `${basePath}${PRODUCTS_PATH}`,
    search: "",
  } as const;
}

/**
 * Builds `images` for next.config.ts. Pure so it can be tested: the optimizer
 * may only fetch product photos from the media origin, and local IPs stay
 * blocked unless the dev-only opt-in variable is exactly "1".
 */
export function buildImagesConfig(env: ImageConfigEnv): ImagesConfig {
  const baseUrl = env.NEXT_PUBLIC_MEDIA_BASE_URL || DEFAULT_MEDIA_BASE_URL;
  return {
    remotePatterns: [mediaRemotePattern(baseUrl)],
    minimumCacheTTL: IMAGE_CACHE_TTL_SECONDS,
    dangerouslyAllowLocalIP: env.NEXT_IMAGES_ALLOW_LOCAL_IP === LOCAL_IP_OPT_IN,
  };
}
