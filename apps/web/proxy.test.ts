import { AsyncLocalStorage } from "node:async_hooks";

import { describe, expect, it, vi } from "vitest";

// The proxy's handlers are not under test, only where Next runs it: stub them so importing the config pulls in neither
// Clerk nor next-intl's middleware.
vi.mock("@clerk/nextjs/server", () => ({ clerkMiddleware: () => () => undefined }));
vi.mock("next-intl/middleware", () => ({ default: () => () => undefined }));

// Next installs AsyncLocalStorage as a global in its own runtime; its matcher helper expects it before it loads.
(globalThis as { AsyncLocalStorage?: unknown }).AsyncLocalStorage = AsyncLocalStorage;
const { unstable_doesMiddlewareMatch } = await import("next/experimental/testing/server");
const { config } = await import("./proxy");
const runs = (url: string) => unstable_doesMiddlewareMatch({ config, url });

describe("proxy matcher", () => {
  it.each([
    "/",
    "/en",
    "/es/projects",
    "/en/ana.b/proj/brain",
    "/en/owner/proj/handbook.v2",
    "/en/owner/next.js/brain",
    "/en/ana.gifts/p/b",
    "/en/o/p/react.jsx",
    "/en/owner/proj/brand.icons/history",
    "/en/o/p/next.js",
    "/o/p/docs.html",
    "/en/o/p/notes.txt",
    "/en/o/next.js",
    "/art/proj/brain",
    "/brand/proj/rose.svg",
    "/en/owner/proj/notes.json",
    "/en/owner/proj/brain/blocks/sha256:abc",
    "/apiary",
  ])("runs on %s", (url) => {
    expect(runs(url)).toBe(true);
  });

  it.each([
    "/api",
    "/api/b/owner/proj/brain",
    "/.well-known/empireo.json",
    "/_next/static/chunk.js",
    "/art/rose.svg",
    "/brand/mark.png",
    "/favicon.ico",
    "/icon.svg",
    "/en/opengraph-image.png",
    "/en/opengraph-image",
    "/robots.txt",
    "/brand/og-image.svg",
  ])("skips %s", (url) => {
    expect(runs(url)).toBe(false);
  });
});
