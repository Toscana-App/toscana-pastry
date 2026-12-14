import { describe, expect, it } from "vitest";
import nextConfig from "../../next.config";
import {
  DEFAULT_MEDIA_BASE_URL,
  IMAGE_CACHE_TTL_SECONDS,
  buildImagesConfig,
} from "./imageConfig";

describe("buildImagesConfig", () => {
  it("allows only the products path under the media base URL", () => {
    const config = buildImagesConfig({
      NEXT_PUBLIC_MEDIA_BASE_URL: "https://img.example.com/media",
    });

    expect(config.remotePatterns).toEqual([
      {
        protocol: "https",
        hostname: "img.example.com",
        port: "",
        pathname: "/media/products/**",
        search: "",
      },
    ]);
  });

  it("keeps the port and ignores a trailing slash", () => {
    const config = buildImagesConfig({
      NEXT_PUBLIC_MEDIA_BASE_URL: "http://localhost:8000/media/",
    });

    expect(config.remotePatterns).toEqual([
      {
        protocol: "http",
        hostname: "localhost",
        port: "8000",
        pathname: "/media/products/**",
        search: "",
      },
    ]);
  });

  it("uses the bucket root when the base URL has no path", () => {
    const config = buildImagesConfig({
      NEXT_PUBLIC_MEDIA_BASE_URL: "https://img.example.com",
    });

    expect(config.remotePatterns).toEqual([
      expect.objectContaining({ pathname: "/products/**" }),
    ]);
  });

  it("falls back to the local API media URL when the variable is missing", () => {
    const config = buildImagesConfig({});

    expect(DEFAULT_MEDIA_BASE_URL).toBe("http://localhost:8000/media");
    expect(config.remotePatterns).toEqual([
      {
        protocol: "http",
        hostname: "localhost",
        port: "8000",
        pathname: "/media/products/**",
        search: "",
      },
    ]);
  });

  it("rejects a media base URL that is not http or https", () => {
    expect(() =>
      buildImagesConfig({ NEXT_PUBLIC_MEDIA_BASE_URL: "ftp://img.example.com/media" }),
    ).toThrow(/NEXT_PUBLIC_MEDIA_BASE_URL/);
  });

  it("caches optimized images for 30 days", () => {
    expect(IMAGE_CACHE_TTL_SECONDS).toBe(2_592_000);
    expect(buildImagesConfig({}).minimumCacheTTL).toBe(2_592_000);
  });

  it("keeps local IPs blocked in production without the dev variable", () => {
    const config = buildImagesConfig({ NODE_ENV: "production" });

    expect(config.dangerouslyAllowLocalIP).toBe(false);
  });

  it("does not allow local IPs just because NODE_ENV is development", () => {
    const config = buildImagesConfig({ NODE_ENV: "development" });

    expect(config.dangerouslyAllowLocalIP).toBe(false);
  });

  it("allows local IPs only when NEXT_IMAGES_ALLOW_LOCAL_IP is 1", () => {
    expect(
      buildImagesConfig({ NEXT_IMAGES_ALLOW_LOCAL_IP: "1" }).dangerouslyAllowLocalIP,
    ).toBe(true);
    expect(
      buildImagesConfig({ NEXT_IMAGES_ALLOW_LOCAL_IP: "true" }).dangerouslyAllowLocalIP,
    ).toBe(false);
  });
});

describe("next.config images", () => {
  it("is built from the current environment", () => {
    expect(nextConfig.images).toEqual(buildImagesConfig(process.env));
  });
});
