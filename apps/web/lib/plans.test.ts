import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";

import { CATALOGUE, isPlan, LIMITS, PLAN_IDS, told } from "./plans";

describe("the plan catalogue", () => {
  it("is the API's", () => {
    const read = (path: string) => readFileSync(resolve(__dirname, path), "utf8");
    expect(read("./plans.json")).toBe(read("../../api/src/empireo_api/plans.json"));
  });

  it("has a name for every plan and words for every limit, in both languages", () => {
    expect(CATALOGUE.plans.map((p) => p.id)).toEqual([...PLAN_IDS]);
    for (const { Plans } of [en, es]) {
      expect(Object.keys(Plans.name)).toEqual([...PLAN_IDS]);
      expect(Object.keys(Plans.limit)).toEqual([...LIMITS]);
    }
  });

  it("tells limits in order, and one without a ceiling", () => {
    expect(told({ storage_gb: 25, private_brains: null })).toEqual([
      { name: "private_brains", count: -1 },
      { name: "storage_gb", count: 25 },
    ]);
    expect(isPlan("registry") && !isPlan("team") && !isPlan(null)).toBe(true);
  });
});
