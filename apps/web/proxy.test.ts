import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

// config.matcher has to stay a literal for Next to analyse it, so the test reads it from the source instead of importing
// the proxy (which would pull in Clerk).
const source = readFileSync(path.resolve(process.cwd(), "proxy.ts"), "utf8");
const literal = /matcher:\s*\[\s*("(?:[^"\\]|\\.)*")/.exec(source)?.[1];
const matcher = new RegExp(`^${JSON.parse(literal ?? '""')}$`);

describe("proxy matcher", () => {
  it.each([
    "/",
    "/en",
    "/es/projects",
    "/en/ana.b/proj/brain",
    "/en/owner/proj/handbook.v2",
    "/en/owner/proj/brain/blocks/sha256:abc",
    "/en/owner/proj/notes.json",
    "/apiary",
  ])("runs on %s", (pathname) => {
    expect(matcher.test(pathname)).toBe(true);
  });

  it.each(["/api/b/owner/proj/brain", "/api", "/_next/static/chunk.js", "/art/rose.svg", "/brand/mark.png", "/favicon.ico", "/robots.txt"])(
    "skips %s",
    (pathname) => {
      expect(matcher.test(pathname)).toBe(false);
    },
  );
});
