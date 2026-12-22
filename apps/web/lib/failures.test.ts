import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";

import { describeFailure, INSTALL_FAILURES, PLAN_FAILURES, PLAN_OWN } from "./failures";

const has = (catalog: Record<string, unknown>, path: string) =>
  typeof path.split(".").reduce<unknown>((node, k) => (node && typeof node === "object" ? (node as Record<string, unknown>)[k] : undefined), catalog) === "string";

describe("failures", () => {
  it("has words in both languages for every code the API records", () => {
    for (const catalog of [en, es]) {
      for (const code of INSTALL_FAILURES) expect(has(catalog, `Errors.${code}`), code).toBe(true);
      for (const code of PLAN_FAILURES) {
        const own = (PLAN_OWN as readonly string[]).includes(code);
        expect(has(catalog, own ? `Proposals.failure.code.${code}` : `Errors.${code}`), code).toBe(true);
      }
    }
  });

  it("says a known code in words, quoting the reason only where the message carries it", () => {
    expect(describeFailure("plan", { code: "no_target_head", message: "the target branch has nothing published" })).toEqual({
      kind: "known",
      namespace: "Proposals.failure.code",
      key: "no_target_head",
      quote: null,
    });
    expect(describeFailure("plan", { code: "target_not_installed", message: "the brain would fetch 9 bytes; the limit is 1" })).toEqual({
      kind: "known",
      namespace: "Proposals.failure.code",
      key: "target_not_installed",
      quote: "the brain would fetch 9 bytes; the limit is 1",
    });
    expect(describeFailure("plan", { code: "host_not_allowed", message: "invalid external registry" })).toMatchObject({ namespace: "Errors", key: "host_not_allowed" });
    expect(describeFailure("install", { code: "too_large", message: "limit" })).toMatchObject({ namespace: "Errors", key: "too_large", quote: "limit" });
  });

  it("quotes an unknown code's message, and says no reason came when there is none", () => {
    expect(describeFailure("install", { code: "said", message: "boom" })).toEqual({ kind: "quoted", message: "boom" });
    expect(describeFailure("plan", { code: "network" })).toEqual({ kind: "unknown" });
    expect(describeFailure("install", null)).toEqual({ kind: "unknown" });
  });
});
