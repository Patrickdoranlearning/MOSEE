import type { NextConfig } from "next";

import path from "node:path";

const root = path.resolve(process.cwd(), "..");

const nextConfig: NextConfig = {
  outputFileTracingRoot: root,
  turbopack: { root },
  outputFileTracingIncludes: {
    "/stocks": ["../data/ticker_data_enhanced.csv"],
    "/api/knowledge-base": ["../knowledge_base/*/*.{txt,md}"],
  },
  reactCompiler: true,
};

export default nextConfig;
