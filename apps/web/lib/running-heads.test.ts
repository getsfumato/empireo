import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { PLATES } from "@/components/plates";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

const APP = path.resolve(process.cwd(), "app");
const CANTICA = /PARADISO|PURGATORIO|INFERNO/;
const ROMAN = /\b[IVXLCDM]+\b/;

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

function assertName(name: string, where: string) {
  expect(name, where).not.toContain(" · ");
  expect(name, where).not.toMatch(CANTICA);
  expect(name, where).not.toMatch(ROMAN);
}

/** A head attribute: a literal, a quoted expression, or `t("runningHead")`. */
function headValue(tag: string, file: string): string | null {
  const match = /head=(?:"([^"]*)"|'([^']*)'|\{"([^"]*)"\}|\{'([^']*)'\}|\{t\("([^"]*)"\)\})/.exec(tag);
  if (!match) return null;
  const literal = match[1] ?? match[2] ?? match[3] ?? match[4];
  if (literal) return literal;
  if (match[5] !== "runningHead" || !file.endsWith(`[brain]${path.sep}error.tsx`)) return null;
  expect(en.BrainError.runningHead).toBe(es.BrainError.runningHead);
  return en.BrainError.runningHead;
}

function plateValue(tag: string): string | null {
  const match = /plate=(?:"([^"]*)"|'([^']*)'|\{"([^"]*)"\})/.exec(tag);
  return match ? (match[1] ?? match[2] ?? match[3] ?? null) : null;
}

function pageHeads(): Head[] {
  const found: Head[] = [];
  for (const file of walk(APP)) {
    const text = readFileSync(file, "utf8");
    const rel = path.relative(APP, file);
    for (const tag of text.matchAll(/<Runhead\b[^>]*>/g)) {
      const head = headValue(tag[0], rel);
      if (!head) continue;
      found.push({ file: rel, head, plate: plateValue(tag[0]) });
    }
    for (const bare of text.matchAll(/<div className="runhead">\s*<b>([^<]+)<\/b>/g)) {
      const plate = /<PlateMark\s+plate="([^"]+)"/.exec(text)?.[1] ?? null;
      found.push({ file: rel, head: bare[1], plate });
    }
    // the loading skeleton holds the plate's place empty until the page draws its own running head
    if (!rel.endsWith("loading.tsx") && text.includes('className="margin"') && text.includes('className="folio')) {
      expect([...text.matchAll(/<Runhead\b/g)], rel).toHaveLength(1);
    }
  }
  return found;
}

describe("running heads", () => {
  const pages = pageHeads();

  it("are a name only, on one of the six plates", () => {
    expect(pages.length).toBeGreaterThan(10);
    for (const row of pages) {
      assertName(row.head, row.file);
      if (row.plate) expect(Object.keys(PLATES), row.file).toContain(row.plate);
    }
    const search = pages.find((row) => row.file.endsWith(`${path.sep}search${path.sep}page.tsx`));
    expect(search?.head).toBe("MARTE");
    expect(search?.plate).toBe("rings");
    const brainError = pages.find((row) => row.file.endsWith(`[brain]${path.sep}error.tsx`));
    expect(brainError?.head).toBe("STIGIA");
    expect(brainError?.plate).toBe("folio");
  });

  it("gives each surface its own name, except the proposal list and detail", () => {
    const byName = new Map<string, string[]>();
    for (const row of pages) {
      const files = byName.get(row.head) ?? [];
      files.push(row.file);
      byName.set(row.head, files);
    }
    for (const catalog of [en, es]) {
      assertName(catalog.AppError.runningHead, "AppError");
      assertName(catalog.NotFound.runningHead, "NotFound");
      assertName(catalog.BrainError.runningHead, "BrainError");
    }
    expect(en.AppError.runningHead).toBe(es.AppError.runningHead);
    expect(en.NotFound.runningHead).toBe(es.NotFound.runningHead);
    expect(en.BrainError.runningHead).toBe(es.BrainError.runningHead);
    expect(byName.has(en.AppError.runningHead)).toBe(false);
    expect(byName.has(en.NotFound.runningHead)).toBe(false);
    expect(byName.get(en.BrainError.runningHead)).toHaveLength(1);
    const shared = [...byName.entries()].filter(([, files]) => files.length > 1);
    expect(shared.map(([name]) => name)).toEqual(["MERCURIO"]);
    expect(shared[0][1]).toHaveLength(2);
    expect(new Set([en.AppError.runningHead, en.NotFound.runningHead, en.BrainError.runningHead]).size).toBe(3);
  });
});
