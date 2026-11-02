import type { NextConfig } from "next";

// STATIC_EXPORT=1 (single-service hosting): the interface is exported as static files that the Python server
// serves itself, on the same address as the API. Build it with NEXT_PUBLIC_SAME_ORIGIN=1.
// BACKEND_URL (public sharing build): the web server forwards /api/* to the private backend.
// NEXT_DIST_DIR keeps that build apart from `npm run dev`.
const staticExport = process.env.STATIC_EXPORT === "1";
const backend = process.env.BACKEND_URL;

const nextConfig: NextConfig = {
  reactStrictMode: true,
  distDir: process.env.NEXT_DIST_DIR || ".next",
  ...(staticExport
    ? { output: "export" as const, images: { unoptimized: true } }
    : {
        async rewrites() {
          return backend ? [{ source: "/api/:path*", destination: `${backend}/api/:path*` }] : [];
        },
      }),
};
export default nextConfig;
