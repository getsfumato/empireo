/** @vitest-environment jsdom */
import { readFileSync } from "node:fs";
import path from "node:path";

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
  it("copies the full digest and pages only past what is loaded", () => {
    expect(rows).toHaveLength(67);
    const first = rows[0].digest;
    const { unmount } = render(
      <HistoryRail rows={rows} headDigest={first} historyCount={67} offset={0} pageSize={200} hrefFor={(next) => `/h?offset=${next}`} />,
    );
    const shown = document.querySelector(`[title="${first}"]`);
    expect(shown?.tagName).toBe("BUTTON");
    expect(shown?.getAttribute("title")).toBe(first);
    expect(shown?.textContent?.includes(first)).toBe(false);
    expect(screen.queryByRole("link", { name: "historyNext" })).toBeNull();
    unmount();

    render(<HistoryRail rows={rows} headDigest={first} historyCount={68} offset={0} pageSize={200} hrefFor={(next) => `/h?offset=${next}`} />);
    expect(screen.getByRole("link", { name: "historyNext" }).getAttribute("href")).toBe("/h?offset=200");
  });

  it("keeps a parent link when that snapshot is further back", () => {
    const child: SnapshotOut = { ...rows[0], parents: ["sha256:" + "ab".repeat(32)] };
    render(<HistoryRail rows={[child]} headDigest={child.digest} historyCount={1} offset={0} pageSize={200} hrefFor={() => "/h"} />);
    const link = screen.getByRole("link");
    expect(link.getAttribute("href")).toBe("#s-" + "ab".repeat(32).slice(0, 12));
    expect(link.closest(".parent")?.textContent).toContain("parentFurther");
  });
});
