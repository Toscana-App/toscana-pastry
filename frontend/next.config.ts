import type { NextConfig } from "next";
import { buildImagesConfig } from "./src/lib/imageConfig";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  images: buildImagesConfig(process.env),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
