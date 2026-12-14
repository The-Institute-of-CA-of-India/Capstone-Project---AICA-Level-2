import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // In development Next logs server action calls with their arguments. Off, so
  // that vault passwords can never appear in a terminal or log file.
  logging: { serverFunctions: false },
  turbopack: { root: import.meta.dirname },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "same-origin" },
        ],
      },
      {
        source: "/sw.js",
        headers: [{ key: "Cache-Control", value: "no-cache" }],
      },
    ];
  },
};

export default nextConfig;
