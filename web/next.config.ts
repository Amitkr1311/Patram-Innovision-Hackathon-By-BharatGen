import type { NextConfig } from "next";

// The build is a folder of static files that the API serves, so everything runs on one port.
// In development, Next runs on its own port and passes /api on.
const config: NextConfig =
  process.env.NODE_ENV === "development"
    ? {
        rewrites: async () => [{ source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" }],
        experimental: { proxyTimeout: 300_000 },
      }
    : { output: "export" };

export default config;
