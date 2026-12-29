import { describe, expect, it } from "vitest";
import { buildRobots, buildSitemap } from "./seoFiles";

describe("seoFiles", () => {
  it("blocks private areas and links the sitemap", () => {
    const robots = buildRobots("https://example.com");
    expect(robots).toContain("Disallow: /admin\n");
    expect(robots).toContain("Sitemap: https://example.com/sitemap.xml");
  });

  it("omits the sitemap when the site origin is unknown", () => {
    expect(buildRobots(undefined)).not.toContain("Sitemap:");
  });

  it("lists the public pages", () => {
    const sitemap = buildSitemap("https://example.com");
    expect(sitemap).toContain("<loc>https://example.com/</loc>");
    expect(sitemap).toContain("<loc>https://example.com/contact</loc>");
  });
});
