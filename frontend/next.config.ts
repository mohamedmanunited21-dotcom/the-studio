import type { NextConfig } from "next";

// Public sharing build: BACKEND_URL makes the web server forward /api/* to the (private) backend,
// so visitors only ever talk to one address. NEXT_DIST_DIR keeps that build apart from `npm run dev`.
const backend = process.env.BACKEND_URL;

const nextConfig: NextConfig = {
  reactStrictMode: true,
  distDir: process.env.NEXT_DIST_DIR || ".next",
  async rewrites() {
    return backend ? [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] : [];
  },
};
export default nextConfig;
