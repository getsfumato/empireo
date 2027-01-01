import { en } from "@/content/legal/en";
import { es } from "@/content/legal/es";
import type { Locale } from "@/i18n/routing";

export const LEGAL_DOCS = ["terms", "privacy", "refunds"] as const;
export type LegalDoc = (typeof LEGAL_DOCS)[number];

/** A paragraph, or a list. `{name}` stands for one of `FACTS`. */
export type Said = string | string[];
export type LegalText = { title: string; lede: string; sections: { title: string; body: Said[] }[] };
export type LegalTexts = Record<LegalDoc, LegalText>;

/** What only the operator can say. While one of them is missing the three pages are drafts: they say so, search engines
 * are told to leave them out, and nothing links to them. A lawyer reads the text before the last one is filled in.
 * See docs/legal.md. */
export const FACTS: Record<"company" | "address" | "contact" | "hosting" | "runtime" | "law" | "effective", string | null> = {
  company: null, // the legal name that operates Empireo, with its form and country
  address: null, // its postal address
  contact: null, // the email address for support, privacy and refunds
  hosting: null, // who runs the servers and the storage, and in which country
  runtime: null, // who runs the remote runtime that answers searches; null while there is none, and its line is left out
  law: null, // the law and the courts of the terms
  effective: null, // YYYY-MM-DD
};
/** The one fact that may be missing for good: a deployment without the remote runtime has nobody to name. */
const OPTIONAL = new Set(["runtime"]);
export const isDraft = (facts: typeof FACTS = FACTS) => Object.entries(facts).some(([name, value]) => !value && !OPTIONAL.has(name)) || !/^\d{4}-\d{2}-\d{2}$/.test(facts.effective ?? "");

export const TEXTS: Record<Locale, LegalTexts> = { en, es };

/** The text with its facts in place; one that is missing shows as [name]. */
export const filled = (text: string, facts: typeof FACTS = FACTS) =>
  text.replace(/\{(\w+)\}/g, (_, name: string) => facts[name as keyof typeof FACTS] || `[${name}]`);

/** The items of a list that apply: one that names an optional fact goes with it. */
export const applying = (items: string[], facts: typeof FACTS = FACTS) =>
  items.filter((item) => ![...OPTIONAL].some((name) => item.includes(`{${name}}`) && !facts[name as keyof typeof FACTS]));
