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

  describe("Garage public domain (US-IMG-04)", () => {
    it("allows only that exact host when Garage serves the bucket on its own domain", () => {
      const config = buildImagesConfig({
        NEXT_PUBLIC_MEDIA_BASE_URL: "https://img.toscana.example",
      });

      expect(config.remotePatterns).toEqual([
        {
          protocol: "https",
          hostname: "img.toscana.example",
          port: "",
          pathname: "/products/**",
          search: "",
        },
      ]);
    });

    it("keeps the bucket web endpoint host exact, with no subdomain wildcard", () => {
      const config = buildImagesConfig({
        NEXT_PUBLIC_MEDIA_BASE_URL: "https://toscana-images.web.garage.example",
      });

      expect(config.remotePatterns).toEqual([
        expect.objectContaining({
          hostname: "toscana-images.web.garage.example",
          pathname: "/products/**",
        }),
      ]);
    });

    it("keeps the path prefix when a proxy serves the bucket under a path", () => {
      // Garage's web endpoint picks the bucket by Host, never by path, so a
      // path prefix only exists behind a reverse proxy on the site's domain.
      const config = buildImagesConfig({
        NEXT_PUBLIC_MEDIA_BASE_URL: "https://www.toscana.example/media",
      });

      expect(config.remotePatterns).toEqual([
        {
          protocol: "https",
          hostname: "www.toscana.example",
          port: "",
          pathname: "/media/products/**",
          search: "",
        },
      ]);
    });

    it("never produces a wildcard host", () => {
      const bases = [
        "https://img.toscana.example",
        "https://toscana-images.web.garage.example",
        "https://www.toscana.example/media",
      ];

      for (const base of bases) {
        const [pattern] = buildImagesConfig({
          NEXT_PUBLIC_MEDIA_BASE_URL: base,
        }).remotePatterns as Array<{ hostname: string }>;
        expect(pattern.hostname).not.toContain("*");
      }
    });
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
      buildImagesConfig({
        NEXT_PUBLIC_MEDIA_BASE_URL: "ftp://img.example.com/media",
      }),
    ).toThrow(/NEXT_PUBLIC_MEDIA_BASE_URL/);
  });

  it.each([
    ["a whole-domain wildcard", "https://*.garage.example"],
    ["a double wildcard", "https://**.toscana.example/media"],
  ])("rejects %s in the media host", (_label, base) => {
    expect(() =>
      buildImagesConfig({ NEXT_PUBLIC_MEDIA_BASE_URL: base }),
    ).toThrow(/NEXT_PUBLIC_MEDIA_BASE_URL must not contain a wildcard host/);
  });

  it.each([
    ["user and password", "https://reader:s3cret@img.toscana.example"],
    ["user only", "https://reader@img.toscana.example"],
  ])(
    "rejects a media base URL with %s, without echoing them",
    (_label, base) => {
      let message = "";
      try {
        buildImagesConfig({ NEXT_PUBLIC_MEDIA_BASE_URL: base });
      } catch (error) {
        message = (error as Error).message;
      }

      expect(message).toMatch(
        /NEXT_PUBLIC_MEDIA_BASE_URL must not include a user or password/,
      );
      expect(message).not.toContain("reader");
      expect(message).not.toContain("s3cret");
    },
  );

  it("requires https for the media base URL in production", () => {
    expect(() =>
      buildImagesConfig({
        NEXT_PUBLIC_MEDIA_BASE_URL: "http://img.toscana.example",
        NODE_ENV: "production",
      }),
    ).toThrow(/NEXT_PUBLIC_MEDIA_BASE_URL must use https in production/);
  });

  it("accepts an https media base URL in production", () => {
    const config = buildImagesConfig({
      NEXT_PUBLIC_MEDIA_BASE_URL: "https://img.toscana.example",
      NODE_ENV: "production",
    });

    expect(config.remotePatterns).toEqual([
      expect.objectContaining({
        protocol: "https",
        hostname: "img.toscana.example",
      }),
    ]);
  });

  it("keeps the local default when the variable is missing in a production build", () => {
    // CI builds without the variable; only a configured value must be https.
    expect(() => buildImagesConfig({ NODE_ENV: "production" })).not.toThrow();
  });

  it("allows an http media base URL outside production", () => {
    expect(() =>
      buildImagesConfig({
        NEXT_PUBLIC_MEDIA_BASE_URL: "http://192.168.1.10:3902",
        NODE_ENV: "development",
      }),
    ).not.toThrow();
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
      buildImagesConfig({ NEXT_IMAGES_ALLOW_LOCAL_IP: "1" })
        .dangerouslyAllowLocalIP,
    ).toBe(true);
    expect(
      buildImagesConfig({ NEXT_IMAGES_ALLOW_LOCAL_IP: "true" })
        .dangerouslyAllowLocalIP,
    ).toBe(false);
  });
});

describe("next.config images", () => {
  it("is built from the current environment", () => {
    expect(nextConfig.images).toEqual(buildImagesConfig(process.env));
  });
});
