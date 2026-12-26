import { describe, expect, it } from "vitest";

import { isMonth, kb, monthBeside } from "./format";

describe("months of usage", () => {
  it("steps over the end of a year", () => {
    expect(monthBeside("2026-12", 1)).toBe("2027-01");
    expect(monthBeside("2026-01", -1)).toBe("2025-12");
  });

  it("takes only a month from the address", () => {
    expect(["2026-12", "2026-13", "2026-1", "0000-01", undefined, ["2026-12"]].map(isMonth)).toEqual([true, false, false, false, false, false]);
  });

  it("writes gigabytes as gigabytes", () => {
    expect(kb(700 * 1024 ** 2)).toBe("700.0 MB");
    expect(kb(1.44 * 1024 ** 3)).toBe("1.4 GB");
    expect(kb(1.44 * 1024 ** 3, "es")).toBe("1,4 GB");
  });

  it("never reads 1024 of a unit", () => {
    expect(kb(1024 ** 2 - 1)).toBe("1.0 MB");
    expect(kb(1024 ** 3 - 1)).toBe("1.0 GB");
  });
});
