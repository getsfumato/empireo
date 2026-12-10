import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { PLATES } from "@/components/plates";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

const APP = path.resolve(process.cwd(), "app");

function walk(dir: string): string[] {
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) out.push(...walk(full));
    else if (name.endsWith(".tsx")) out.push(full);
  }
  return out;
}

type Head = { file: string; head: string; plate: string | null };

function pageHeads(): Head[] {
  const found: Head[] = [];
  for (const file of walk(APP)) {
    const text = readFileSync(file, "utf8");
    const rel = path.relative(APP, file);
    for (const match of text.matchAll(/<Runhead\s+head="([^"]+)"\s+plate="([^"]+)"/g)) {
      found.push({ file: rel, head: match[1], plate: match[2] });
    }
    const bare = text.match(/<div className="runhead">\s*<b>([^<]+)<\/b>/);
    if (bare) {
      const plate = /<PlateMark\s+plate="([^"]+)"/.exec(text)?.[1] ?? null;
      found.push({ file: rel, head: bare[1], plate });
    }
  }
  return found;
}

describe("running heads", () => {
  const pages = pageHeads();

  it("are a name only, on one of the six plates", () => {
    expect(pages.length).toBeGreaterThan(10);
    for (const row of pages) {
      expect(row.head, row.file).not.toContain(" · ");
      expect(row.head, row.file).not.toMatch(/PARADISO|PURGATORIO|INFERNO/);
      if (row.plate) expect(Object.keys(PLATES), row.file).toContain(row.plate);
    }
    const search = pages.find((row) => row.file.endsWith(`${path.sep}search${path.sep}page.tsx`));
    expect(search?.head).toBe("MARTE");
    expect(search?.plate).not.toBe("folio");
  });

  it("gives each surface its own name, except the proposal list and detail", () => {
    const byName = new Map<string, string[]>();
    for (const row of pages) {
      const files = byName.get(row.head) ?? [];
      files.push(row.file);
      byName.set(row.head, files);
    }
    const shared = [...byName.entries()].filter(([, files]) => files.length > 1);
    expect(shared).toEqual([["MERCURIO", expect.arrayContaining([expect.stringContaining("proposals")])]]);
    expect(shared[0][1]).toHaveLength(2);
    expect(en.AppError.runningHead).toBe(es.AppError.runningHead);
    expect(en.NotFound.runningHead).toBe(es.NotFound.runningHead);
    const notice = [en.AppError.runningHead, en.NotFound.runningHead];
    for (const name of notice) expect(byName.has(name)).toBe(false);
    expect(new Set(notice).size).toBe(2);
  });
});
