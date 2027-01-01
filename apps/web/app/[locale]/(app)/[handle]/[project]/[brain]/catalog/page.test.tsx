/** @vitest-environment jsdom */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const getBrain = vi.hoisted(() => vi.fn());
const getCatalog = vi.hoisted(() => vi.fn());
const getCatalogSources = vi.hoisted(() => vi.fn());
const redirect = vi.hoisted(() =>
  vi.fn((href: string) => {
    throw new Error(`redirect:${href}`);
  }),
);

vi.mock("next-intl/server", () => ({
  getTranslations: async () => (key: string, values?: { n?: number; from?: number; to?: number; total?: number }) => {
    if (key === "includingSubclasses") return `${values?.n} sources, including subclasses`;
    if (key === "range") return `${values?.from}–${values?.to} of ${values?.total}`;
    if (key === "sourcesCount") return `${values?.n} sources`;
    if (key === "classesCount") return `${values?.n} classes`;
    return key;
  },
  setRequestLocale: () => undefined,
}));

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string) => key,
}));

vi.mock("next/navigation", () => ({
  redirect,
  notFound: () => {
    throw new Error("notFound");
  },
}));

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/brains", () => ({ getBrain }));
vi.mock("@/lib/reader", async () => {
  const actual = await vi.importActual<typeof import("@/lib/reader")>("@/lib/reader");
  return { ...actual, getCatalog, getCatalogSources };
});

import CatalogPage from "./page";

const klass = {
  reference: "topic/science",
  class_id: "sha256:" + "11".repeat(32),
  scheme: "topic",
  label: "science",
  broader: [],
  narrower: ["sha256:" + "22".repeat(32)],
  direct_source_count: 1,
  effective_source_count: 165,
};

const catalog = {
  snapshot: "sha256:" + "aa".repeat(32),
  schemes: [{ name: "topic", exclusive: true, classes: [klass], roots: [klass] }],
  unclassified_count: 85,
  source_count: 200,
};

function row(id: string, title: string) {
  return { block_id: id, memory_type: "canonical", title, detail: null, resolvable: true, origin: title, kind: null, media_type: "text/plain", size: 12 };
}

async function show(query: Record<string, string> = {}) {
  const ui = await CatalogPage({
    params: Promise.resolve({ locale: "en", handle: "alice", project: "p", brain: "notes" }),
    searchParams: Promise.resolve(query),
  });
  return render(ui);
}

beforeEach(() => {
  getBrain.mockResolvedValue({ head: { tag: "latest" } });
  getCatalog.mockResolvedValue(catalog);
  getCatalogSources.mockImplementation(async (_path: string, reference: string | null, offset: number, _limit: number, membership: string) => {
    if (membership === "unclassified") {
      const start = offset;
      const rows = Array.from({ length: Math.max(0, Math.min(80, 85 - start)) }, (_, i) => row(`sha256:u${start + i}`, `loose-${start + i}`));
      return { reference: null, class_id: null, membership, rows, matched: 85, offset, limit: 80, truncated: start + rows.length < 85 };
    }
    const matched = membership === "direct" ? 1 : 165;
    const rows = offset >= matched ? [] : [row(`sha256:c${offset}`, membership === "direct" ? "direct-source" : `effective-${offset}`)];
    return { reference, class_id: klass.class_id, membership, rows, matched, offset, limit: 80, truncated: offset + rows.length < matched };
  });
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("catalog page", () => {
  it("loads the tree and unclassified sources without asking for a class page", async () => {
    await show();
    expect(getCatalog).toHaveBeenCalledOnce();
    expect(getCatalogSources).toHaveBeenCalledTimes(1);
    expect(getCatalogSources.mock.calls[0]?.[4]).toBe("unclassified");
    expect(screen.getByText("science")).toBeTruthy();
    expect(screen.getByLabelText("165 sources, including subclasses")).toBeTruthy();
    expect(screen.getByText("loose-0")).toBeTruthy();
    expect(screen.queryByText("loose-80")).toBeNull();
    expect(screen.getByText(/pick/)).toBeTruthy();
  });

  it("loads the chosen class and can switch to direct sources", async () => {
    await show({ class: "topic/science" });
    expect(getCatalogSources.mock.calls.some((call) => call[1] === "topic/science" && call[4] === "effective")).toBe(true);
    expect(screen.getByText("effective-0")).toBeTruthy();
    cleanup();
    await show({ class: "topic/science", membership: "direct" });
    expect(getCatalogSources.mock.calls.some((call) => call[1] === "topic/science" && call[4] === "direct")).toBe(true);
    expect(screen.getByText("direct-source")).toBeTruthy();
  });

  it("pages class sources and unclassified sources independently", async () => {
    await show({ class: "topic/science", offset: "80", tag: "v1" });
    expect(getCatalogSources.mock.calls.some((call) => call[1] === "topic/science" && call[2] === 80)).toBe(true);
    expect(screen.getByText("effective-80")).toBeTruthy();
    expect(screen.getByText("loose-0")).toBeTruthy();
    const unclassifiedNext = screen.getByRole("heading", { name: /unclassified/ }).parentElement?.querySelector('[aria-label="next"]');
    expect(unclassifiedNext?.getAttribute("href")).toContain("uoffset=80");
    expect(unclassifiedNext?.getAttribute("href")).toContain("class=topic%2Fscience");
    expect(unclassifiedNext?.getAttribute("href")).toContain("offset=80");
    expect(unclassifiedNext?.getAttribute("href")).toContain("tag=v1");
    cleanup();
    await show({ class: "topic/science", offset: "160", uoffset: "80", tag: "v1" });
    expect(screen.getByText("effective-160")).toBeTruthy();
    expect(screen.getByText("loose-80")).toBeTruthy();
  });

  it("redirects a class offset past the end to the last valid page", async () => {
    await expect(show({ class: "topic/science", offset: "800" })).rejects.toThrow("redirect:");
    expect(redirect).toHaveBeenCalledWith(expect.stringContaining("offset=160"));
  });

  it("keeps the class table when unclassified sources fail", async () => {
    getCatalogSources.mockImplementation(async (_path: string, reference: string | null, offset: number, _limit: number, membership: string) => {
      if (membership === "unclassified") throw new Error("unclassified down");
      return { reference, class_id: klass.class_id, membership, rows: [row("sha256:c0", "effective-0")], matched: 165, offset, limit: 80, truncated: true };
    });
    await show({ class: "topic/science" });
    expect(screen.getByText("effective-0")).toBeTruthy();
    expect(screen.getByText("unclassifiedFailed")).toBeTruthy();
    expect(screen.getByText("retry")).toBeTruthy();
  });

  it("shows the empty catalog prompt when nothing is unclassified", async () => {
    getCatalog.mockResolvedValue({ ...catalog, unclassified_count: 0 });
    await show();
    expect(getCatalogSources).not.toHaveBeenCalled();
    expect(screen.queryByText("unclassified")).toBeNull();
    expect(screen.getByText(/pick/)).toBeTruthy();
  });
});
