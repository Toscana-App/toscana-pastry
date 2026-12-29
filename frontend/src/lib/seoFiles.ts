const DISALLOWED = [
  "/admin",
  "/products",
  "/productos",
  "/pedidos",
  "/presupuestos",
  "/carrito",
  "/checkout",
  "/my-orders",
  "/profile",
  "/dashboard",
  "/login",
];

/** Without a site origin the sitemap line is left out: it must be absolute. */
export function buildRobots(siteUrl: string | undefined): string {
  const lines = ["User-Agent: *", "Allow: /", ...DISALLOWED.map((path) => `Disallow: ${path}`)];
  if (siteUrl) lines.push("", `Sitemap: ${siteUrl}/sitemap.xml`);
  return `${lines.join("\n")}\n`;
}

export function buildSitemap(siteUrl: string): string {
  return `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>${siteUrl}/</loc><changefreq>daily</changefreq><priority>1</priority></url>
  <url><loc>${siteUrl}/contact</loc><changefreq>monthly</changefreq><priority>0.6</priority></url>
</urlset>
`;
}
