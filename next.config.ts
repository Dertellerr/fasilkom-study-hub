import type { NextConfig } from "next";

const backendUrl = (process.env.BACKEND_URL || "http://localhost:8000").replace(
  /\/+$/,
  "",
);

const nextConfig: NextConfig = {
  /* config options here */
  experimental: {
    agentFeedback: true,
    // Sync SCELE (terutama Materi: banyak course + folder) bisa lebih dari
    // 30 detik, batas default proxy rewrite /api/*.
    proxyTimeout: 120_000,
  },
  cacheComponents: true,
  partialPrefetching: true,
  // Frontend tidak membuat API auth sendiri. Semua /api/* diteruskan ke
  // backend FastAPI agar cookie sesi tetap first-party di domain Next.js.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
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
