import { describe, expect, it } from "vitest";

import { atTag } from "./format";

describe("atTag", () => {
  it("leaves the path bare at the default tag", () => {
    expect(atTag("/o/p/b/blocks/x")).toBe("/o/p/b/blocks/x");
  });

  it("keeps the tag being read, encoded", () => {
    expect(atTag("/o/p/b/modules/semantic", "br.a/b")).toBe("/o/p/b/modules/semantic?tag=br.a%2Fb");
  });

  it("adds other query values and drops empty ones", () => {
    expect(atTag("/o/p/b/modules/fact", "v1", { offset: 50, q: "" })).toBe("/o/p/b/modules/fact?offset=50&tag=v1");
    expect(atTag("/o/p/b/catalog", undefined, { class: "a b" })).toBe("/o/p/b/catalog?class=a+b");
  });
});
