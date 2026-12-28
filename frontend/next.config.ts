import type { NextConfig } from "next";
import { BACKEND_URL } from "./frontend_config";

const nextConfig: NextConfig = {
  redirects() {
    return [{ source: "/tool", destination: "/search", permanent: true }];
  },
  async rewrites() {
    const backend = BACKEND_URL.replace(/\/$/, "");
    return ["/ask", "/auth/:path*", "/chats", "/chats/:id", "/documents/:id", "/documents/:id/file"].map((source) => ({
      source,
      destination: backend + source,
    }));
  },
  experimental: {
    agentFeedback: true,
  },
  cacheComponents: true,
  partialPrefetching: true,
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
