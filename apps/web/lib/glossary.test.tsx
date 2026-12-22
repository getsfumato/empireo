import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children, className }: { href: string; children: React.ReactNode; className?: string }) => (
    <a href={href} className={className}>
      {children}
    </a>
  ),
}));

vi.mock("next-intl/server", () => ({
  getTranslations: async () => {
    const { default: messages } = await import("@/messages/en.json");
    return (key: string) => {
      const value = key.split(".").reduce<unknown>((node, part) => (node as Record<string, unknown>)[part], messages.Glossary);
      return typeof value === "string" ? value : key;
    };
  },
}));

import { Glossary } from "@/components/Glossary";
import { Stamp } from "@/components/Stamp";
import { glossaryHref, glossTerms } from "@/lib/glossary";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

const base = "/ada/facultad/simulacion";

describe("glossary", () => {
  it("keeps the three terms in English and says what they mean", () => {
    for (const messages of [en.Glossary, es.Glossary]) {
      expect(messages.merkleRoot.term).toBe("Merkle root");
      expect(messages.scope.term).toBe("scope");
      expect(messages.claimed.term).toBe("claimed");
      expect(messages.merkleRoot.phrase).toContain("Merkle root");
      expect(messages.scope.phrase).toContain("scope");
      expect(messages.claimed.phrase).toContain("claimed");
    }
    expect(en.Glossary.merkleRoot.phrase).toMatch(/block's content hashes/);
    expect(es.Glossary.claimed.phrase).toMatch(/registrala/);
    expect(es.Brain.claimed).toBe("claimed");
    expect(es.Brain.claimedHint).toContain("claimed");
    expect(es.Brain.claimedHint).toMatch(/sumala/);
    // ADR-0008: claimed is a protocol term on every page, and the authenticity states are too
    expect(es.Modules.claimed).toBe("claimed");
    for (const s of ["authorized", "unsigned", "attributable", "unauthorized"] as const) expect(es.Brain.state[s]).toBe(s);
  });

  it("names the kinds gloss as this page, not the module total", () => {
    expect(en.Modules.kinds).toMatch(/this page/);
    expect(en.Modules.ofRows).toMatch(/this page/);
    expect(en.Modules.ofRows).toMatch(/not the whole module/);
    expect(es.Modules.kinds).toMatch(/esta página/);
    expect(es.Modules.ofRows).toMatch(/esta página/);
    expect(es.Modules.ofRows).toMatch(/no del módulo entero/);
  });

  it("renders an anchor for each term", async () => {
    const html = renderToStaticMarkup(await Glossary());
    expect(html).toContain('id="merkle-root"');
    expect(html).toContain('id="scope"');
    expect(html).toContain('id="claimed"');
    expect(html).toContain('tabindex="-1"');
    expect(html).toContain('lang="en"');
    expect(html.match(/tabindex="-1"/g)).toHaveLength(3);
  });

  it("links the words where they appear and leaves neighbouring words alone", () => {
    const html = renderToStaticMarkup(
      <>{glossTerms("Signed without the scope this change required. A claimed key has no Merkle root, and scopes stay put.", base)}</>,
    );
    expect(html).toContain(`href="${base}#scope"`);
    expect(html).toContain(`href="${base}#claimed"`);
    expect(html).toContain(`href="${base}#merkle-root"`);
    expect(html).toContain("gloss-link");
    expect(html).not.toContain(`${base}#scopes`);
    expect(html.match(/href=/g)).toHaveLength(3);
    expect(glossaryHref(base, "nope")).toBeNull();
  });

  it("uses a hash anchor on the same page, including the Spanish seal", () => {
    const html = renderToStaticMarkup(<>{glossTerms(es.Brain.intactWhyUnknown, base, true)}</>);
    expect(html).toContain('href="#merkle-root"');
    expect(html).not.toContain(base);
    const scope = renderToStaticMarkup(<>{glossTerms(es.Brain.overviewWhy.unauthorized, base, true)}</>);
    expect(scope).toContain('href="#scope"');
    expect(en.Brain.intactWhyUnknown).toContain("Merkle root");
    expect(es.Brain.intactWhy).toContain("Merkle root");
  });

  it("links a term inside a nested element and leaves an existing link whole", () => {
    const nested = renderToStaticMarkup(<>{glossTerms(<span>holds the scope</span>, base)}</>);
    expect(nested).toContain("<span>");
    expect(nested).toContain(`href="${base}#scope"`);
    const existing = renderToStaticMarkup(<>{glossTerms(<a href="#keep">the scope holds</a>, base)}</>);
    expect(existing).toContain('href="#keep"');
    expect(existing).not.toContain("#scope");
  });

  it("does not wrap a reason that never uses the terms", () => {
    const why = "No signature refers to this head.";
    expect(glossTerms(why, base)).toBe(why);
    const html = renderToStaticMarkup(<Stamp kind="warn" label="Authenticity" verdict="unsigned" why={why} />);
    expect(html).toContain(why);
    expect(html).not.toContain("href=");
  });

  it("keeps the overview glossary and the modules header on the shared ids", () => {
    const overview = readFileSync(path.resolve(process.cwd(), "app/[locale]/(app)/[handle]/[project]/[brain]/page.tsx"), "utf8");
    expect(overview).toContain("<Glossary");
    expect(overview).toContain("GLOSSARY_IDS.merkleRoot");
    expect(overview).toContain("samePage");
  });
});
