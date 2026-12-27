import type { NextConfig } from "next";

import path from "node:path";

const root = path.resolve(process.cwd(), "..");

const nextConfig: NextConfig = {
  outputFileTracingRoot: root,
  turbopack: { root },
  outputFileTracingIncludes: {
    "/**": ["../data/ticker_data_enhanced.csv"],
    "/api/report/*": ["./fonts/*.ttf"],
    "/api/knowledge-base": ["../knowledge_base/*/*.{txt,md}"],
  },
  reactCompiler: true,
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          // Nobody may show MOSEE inside another site, where clicks could be hijacked.
          { key: "Content-Security-Policy", value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'" },
        ],
      },
      { source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache" }] },
    ];
  },
};

export default nextConfig;
