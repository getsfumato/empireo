import { describe, expect, it } from "vitest";

import { ClientApiError } from "./client-api";
import { pollDelay, worthRetrying } from "./polling";

describe("pollDelay", () => {
  it("grows and stops at thirty seconds", () => {
    expect([0, 1, 2].map(pollDelay)).toEqual([2000, 3000, 4500]);
    expect(pollDelay(50)).toBe(30_000);
  });
});

describe("worthRetrying", () => {
  it("gives up on a refusal and tries again on a failure", () => {
    const at = (status: number) => worthRetrying(new ClientApiError(status, "x", "x"));
    expect([401, 403, 404, 409, 422].map(at)).toEqual([false, false, false, false, false]);
    expect([408, 429, 500, 503].map(at)).toEqual([true, true, true, true]);
    expect(worthRetrying(new TypeError("fetch failed"))).toBe(true);
  });
});
