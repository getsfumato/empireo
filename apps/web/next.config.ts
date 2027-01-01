import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

const API_ORIGIN = process.env.EMPIREO_API_ORIGIN ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // app/global-not-found.tsx: the locale layout is the root, so an address no route matches has no frame without it
  experimental: {
    globalNotFound: true,
    // the /api rewrite gives up after 30 s by default and answers 500; linking and syncing index a registry inline and
    // can take minutes, so the proxy waits as long as the API's own index lock (30 min)
    proxyTimeout: 30 * 60 * 1000,
    // over this, Next forwards part of the body and the API waits for the rest; a draft source has up to 25 MiB
    proxyClientMaxBodySize: "26mb",
  },
  // staging and the previews are the same pages at another address: search engines are told to leave them out
  async headers() {
    const site = process.env.NEXT_PUBLIC_EMPIREO_SITE_URL;
    if (!site || new URL(site).hostname === "empireo.studio") return [];
    return [{ source: "/:path*", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }] }];
  },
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
