import { expect, it } from "vitest";

import { applying, FACTS, filled, isDraft, LEGAL_DOCS, TEXTS } from "./legal";

const shape = (locale: "en" | "es") => LEGAL_DOCS.map((doc) => TEXTS[locale][doc].sections.map((s) => s.body.map((said) => (Array.isArray(said) ? said.length : placeholders(said)))));
const placeholders = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort().join();
const every = (locale: "en" | "es") => LEGAL_DOCS.flatMap((doc) => TEXTS[locale][doc].sections.flatMap((s) => s.body.flat()));

it("says the same in both languages: the same sections, lists and facts", () => {
  expect(shape("es")).toEqual(shape("en"));
  expect(every("es").map(placeholders)).toEqual(every("en").map(placeholders));
});

it("asks only for facts that exist, and shows the missing ones", () => {
  for (const text of [...every("en"), ...every("es")]) for (const name of text.match(/\{\w+\}/g) ?? []) expect(Object.keys(FACTS)).toContain(name.slice(1, -1));
  const none = { ...FACTS, contact: null };
  expect(filled("Write to {contact}.", none)).toBe("Write to [contact].");
  expect(filled("Write to {contact}.", { ...FACTS, contact: "help@empireo.example" })).toBe("Write to help@empireo.example.");
});

it("is a draft until every fact is there", () => {
  const all = Object.fromEntries(Object.keys(FACTS).map((name) => [name, "x"])) as typeof FACTS;
  expect(isDraft(all)).toBe(true); // "x" is not a date
  all.effective = "2027-02-01";
  expect(isDraft(all)).toBe(false);
  expect(isDraft({ ...all, law: null })).toBe(true);
});

it("does without a remote runtime: nobody to name, and no line that names them", () => {
  const all = { ...(Object.fromEntries(Object.keys(FACTS).map((name) => [name, "x"])) as typeof FACTS), effective: "2027-02-01", runtime: null };
  expect(isDraft(all)).toBe(false);
  expect(applying(["{hosting}: servers.", "{runtime}: searches."], all)).toEqual(["{hosting}: servers."]);
  expect(applying(["{runtime}: searches."], { ...all, runtime: "Acme" })).toEqual(["{runtime}: searches."]);
});
