import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";

const keys = (value: unknown, prefix = ""): string[] => {
  if (!value || typeof value !== "object" || Array.isArray(value)) return prefix ? [prefix] : [];
  return Object.entries(value as Record<string, unknown>).flatMap(([key, child]) => keys(child, prefix ? `${prefix}.${key}` : key));
};

describe("translations", () => {
  it("keeps English and Spanish keys in step", () => {
    expect(keys(es).sort()).toEqual(keys(en).sort());
  });

  it("names every BYO registry surface in both languages", () => {
    for (const catalog of [en, es]) {
      expect(catalog.Registries.readWrite).toBeTruthy();
      expect(catalog.Registries.providers.harbor).toBeTruthy();
      expect(catalog.BrainSettings.raceHint).toBeTruthy();
      expect(catalog.BrainSettings.syncErrors.auth_failed).toBeTruthy();
      expect(catalog.Registries.notVerified).toBeTruthy();
      expect(catalog.Registries.allowedHostsOnly).toBeTruthy();
      expect(catalog.Search.failure.runtime_plan_required).toBeTruthy();
      expect(catalog.Search.failure.queries_limit).toBeTruthy();
    }
  });
});
