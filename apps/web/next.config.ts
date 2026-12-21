import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const API_ORIGIN = process.env.EMPIREO_API_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // app/global-not-found.tsx: the locale layout is the root, so an address no route matches has no frame without it
  experimental: { globalNotFound: true },
  async rewrites() {
    // Same-origin API: the browser talks to /api/*, Next forwards to the FastAPI service. Cookies and the
    // registry token endpoint never cross an origin boundary.
    return [
      { source: "/.well-known/empireo.json", destination: `${API_ORIGIN}/.well-known/empireo.json` },
      { source: "/api/:path*", destination: `${API_ORIGIN}/api/:path*` },
    ];
  },
};

const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

export default withNextIntl(nextConfig);
