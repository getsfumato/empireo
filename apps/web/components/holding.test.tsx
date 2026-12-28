/** @vitest-environment jsdom */
import { cleanup, render } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";

import { HoldingNote } from "./HoldingNote";

afterEach(cleanup);
const said = (holding: Parameters<typeof HoldingNote>[0]["holding"], locale: "en" | "es" = "en") =>
  render(
    <NextIntlClientProvider locale={locale} messages={locale === "en" ? en : es}>
      <HoldingNote holding={holding} />
    </NextIntlClientProvider>,
  ).container.textContent;

it("says nothing while there is room, and nothing to who cannot push", () => {
  expect(said({ branches: 5, branch_limit: 5, storage_full: false })).toBe("");
  expect(said({ branches: 50, branch_limit: null, storage_full: false })).toBe("");
  expect(said(null)).toBe("");
});

it("says that pushes are refused, and how many branches are over", () => {
  expect(said({ branches: 0, branch_limit: null, storage_full: true })).toContain("pushes are refused");
  expect(said({ branches: 6, branch_limit: 5, storage_full: false }, "es")).toContain("6 ramas; el plan incluye 5");
});
