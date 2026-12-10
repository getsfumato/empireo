import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));

import { Stamp } from "@/components/Stamp";
import { glossTerms } from "@/lib/glossary";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

const base = "/ada/facultad/simulacion";

describe("glossary", () => {
  it("keeps the three terms in English and says what they mean", () => {
    for (const messages of [en.Glossary, es.Glossary]) {
      expect(messages.merkleRoot.term).toBe("Merkle root");
      expect(messages.scope.term).toBe("scope");
      expect(messages.claimed.term).toBe("claimed");
      expect(messages.merkleRoot.phrase.length).toBeGreaterThan(40);
      expect(messages.scope.phrase).toContain("scope");
      expect(messages.claimed.phrase).toContain("claimed");
    }
    expect(es.Glossary.claimed.phrase).toMatch(/registrala/);
  });

  it("names the kinds gloss as this page, not the module total", () => {
    expect(en.Modules.kinds).toMatch(/this page/);
    expect(en.Modules.ofRows).toMatch(/this page/);
    expect(en.Modules.ofRows).toMatch(/not the whole module/);
    expect(es.Modules.kinds).toMatch(/esta página/);
    expect(es.Modules.ofRows).toMatch(/esta página/);
    expect(es.Modules.ofRows).toMatch(/no del módulo entero/);
  });

  it("links the words where they appear and leaves neighbouring words alone", () => {
    const html = renderToStaticMarkup(
      <Stamp
        kind="bad"
        label="Authenticity"
        verdict="unauthorized"
        why="Signed without the scope this change required. A claimed key has no Merkle root, and scopes stay put."
        glossaryBase={base}
      />,
    );
    expect(html).toContain(`href="${base}#scope"`);
    expect(html).toContain(`href="${base}#claimed"`);
    expect(html).toContain(`href="${base}#merkle-root"`);
    expect(html).not.toContain(`${base}#scopes`);
    expect(html.match(/href=/g)).toHaveLength(3);
  });

  it("does not wrap a reason that never uses the terms", () => {
    const why = "No signature refers to this head.";
    expect(glossTerms(why, base)).toBe(why);
    const html = renderToStaticMarkup(<Stamp kind="warn" label="Authenticity" verdict="unsigned" why={why} />);
    expect(html).toContain(why);
    expect(html).not.toContain("href=");
  });
});
