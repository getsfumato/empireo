/** @vitest-environment jsdom */
import { readFileSync } from "node:fs";
import path from "node:path";
import type { ComponentProps } from "react";

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next-intl", () => ({
  useTranslations: () => (key: string) => key,
  useFormatter: () => ({ dateTime: () => "", relativeTime: () => "" }),
}));

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, ...rest }: { href: string; children: React.ReactNode; className?: string }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

import type { SnapshotOut } from "@/lib/api";
import { historyOffset, snapshotAnchor } from "@/lib/format";

import { HistoryRail } from "./HistoryRail";

const fixturePath = path.resolve(process.cwd(), "../../design/fixtures/simulacion/history.json");
const fixture = JSON.parse(readFileSync(fixturePath, "utf8")) as {
  data: { commits: { digest: string; parents?: string[]; created_at?: string; block_count?: number; authenticity?: string }[] };
};

function row(commit: (typeof fixture.data.commits)[number]): SnapshotOut {
  return {
    digest: commit.digest,
    parents: commit.parents ?? [],
    created_at: commit.created_at ?? null,
    labels: null,
    trust_root_digest: null,
    block_count: commit.block_count ?? 0,
    modules: {},
    authenticity: commit.authenticity ?? "unknown",
    source: "runtime",
  };
}

const rows = fixture.data.commits.map(row);

afterEach(cleanup);

describe("history", () => {
  it("copies the full digest and offers older snapshots only past what is loaded", () => {
    expect(rows).toHaveLength(67);
    const first = rows[0].digest;
    const { unmount } = render(
      <HistoryRail rows={rows} headDigest={first} historyCount={67} offset={0} pageSize={200} base="/h" />,
    );
    const shown = document.querySelector(`[title="${first}"]`);
    expect(shown?.tagName).toBe("BUTTON");
    expect(shown?.getAttribute("title")).toBe(first);
    expect(shown?.textContent?.includes(first)).toBe(false);
    expect(screen.queryByRole("link", { name: "historyOlderWhere" })).toBeNull();
    expect(screen.queryByRole("link", { name: "historyNewerWhere" })).toBeNull();
    const onPage = rows[0].parents.find((parent) => rows.some((entry) => entry.digest === parent));
    expect(onPage).toBeTruthy();
    expect(document.querySelector(`a[href="#${snapshotAnchor(onPage!)}"]`)).toBeTruthy();
    unmount();

    render(<HistoryRail rows={rows} headDigest={first} historyCount={68} offset={0} pageSize={200} base="/h" />);
    const older = screen.getAllByRole("link", { name: "historyOlderWhere" });
    expect(older).toHaveLength(2);
    expect(older[0].getAttribute("href")).toBe("/h?offset=67");
    expect(screen.queryByRole("link", { name: "historyNewerWhere" })).toBeNull();
  });

  it("labels the page towards the head as newer", () => {
    render(<HistoryRail rows={rows} headDigest={rows[0].digest} historyCount={600} offset={200} pageSize={200} base="/h" />);
    const newer = screen.getAllByRole("link", { name: "historyNewerWhere" });
    const older = screen.getAllByRole("link", { name: "historyOlderWhere" });
    expect(newer[0].getAttribute("href")).toBe("/h");
    expect(older[0].getAttribute("href")).toBe("/h?offset=267");
    expect(newer[0].compareDocumentPosition(older[0]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("says a missing parent is on an older page, without a dangling anchor", () => {
    const child: SnapshotOut = { ...rows[0], parents: ["sha256:" + "ab".repeat(32)] };
    render(<HistoryRail rows={[child]} headDigest={child.digest} historyCount={1} offset={0} pageSize={200} base="/h" />);
    const parent = document.querySelector(".parent");
    expect(parent?.querySelector("a")).toBeNull();
    expect(parent?.querySelector("button")?.getAttribute("title")).toBe(child.parents[0]);
    expect(parent?.textContent).toContain("parentFurther");
  });

  it("rejects an offset that is not a safe page index", () => {
    expect(historyOffset(undefined)).toBe(0);
    expect(historyOffset("")).toBe(0);
    expect(historyOffset("200")).toBe(200);
    expect(historyOffset("50")).toBe(50);
    expect(historyOffset("1e21")).toBe(0);
    expect(historyOffset("-1")).toBe(0);
    expect(historyOffset("abc")).toBe(0);
    expect(historyOffset("12.7")).toBe(0);
    expect(historyOffset("100001")).toBe("past");
  });

  it("does not hand the server page's function to the client rail", () => {
    const source = readFileSync(
      path.resolve(process.cwd(), "app/[locale]/(app)/[handle]/[project]/[brain]/history/page.tsx"),
      "utf8",
    );
    const rail = source.slice(source.indexOf("<HistoryRail"), source.indexOf("/>", source.indexOf("<HistoryRail")));
    expect(rail.startsWith("<HistoryRail")).toBe(true);
    expect(rail.includes("=>")).toBe(false);
    expect(rail.includes("hrefFor")).toBe(false);
    expect(rail.includes("base={base}")).toBe(true);
    assertSerializable<ComponentProps<typeof HistoryRail>>(true);
  });
});

/** A function prop typechecks and then throws once the page is a Server Component. `true` stops being assignable. */
function assertSerializable<T extends Record<string, unknown>>(
  value: { [K in keyof T]-?: T[K] extends (...args: never[]) => unknown ? never : true }[keyof T],
) {
  expect(value).toBe(true);
}
