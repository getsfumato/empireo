import { describe, expect, it } from "vitest";

import { atTag, classSourceCount, originName, sourceName } from "./format";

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

describe("classSourceCount", () => {
  it("reads the tree counts and ignores a missing embedded list", () => {
    expect(classSourceCount({ effective_source_count: 4, direct_source_count: 1 })).toBe(4);
    expect(classSourceCount({ sources: ["a", "b"] })).toBe(2);
    expect(classSourceCount({})).toBe(0);
  });
});

describe("originName", () => {
  it("names a file by the end of its path", () => {
    expect(originName("/home/ana/TPs (Quiroga)/TP1_p1.jpg")).toBe("TP1_p1.jpg");
    expect(originName("C:\\docs\\plan.pdf")).toBe("plan.pdf");
    expect(originName("https://example.org/papers/dante.pdf?dl=1#page=2")).toBe("dante.pdf");
  });

  it("keeps the whole address when its end is not a file", () => {
    expect(originName("aulas://courses/30030/resources/1778764/native-v1")).toBe("courses/30030/resources/1778764/native-v1");
    expect(originName("https://example.org")).toBe("example.org");
  });

  it("keeps a sentence, cut when it is long", () => {
    expect(originName("Parcial.pdf — noviembre 2026/27")).toBe("Parcial.pdf — noviembre 2026/27");
    expect(originName("a".repeat(200))).toHaveLength(118);
  });
});

describe("sourceName", () => {
  const row = { block_id: "sha256:ab", media_type: "image/jpeg", origin: "/tmp/p1.jpg" };

  it("prefers a real title", () => {
    expect(sourceName({ ...row, title: "Page one" })).toBe("Page one");
  });

  it("does not take the media type or the id for a title", () => {
    expect(sourceName({ ...row, title: "image/jpeg" })).toBe("p1.jpg");
    expect(sourceName({ ...row, title: "sha256:ab" })).toBe("p1.jpg");
    expect(sourceName({ ...row, title: "image/jpeg", origin: null })).toBeNull();
  });
});
