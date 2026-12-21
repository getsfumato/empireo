import { describe, expect, it } from "vitest";

import { errorDetail } from "./client-api";

describe("errorDetail", () => {
  it("keeps the API's own code and message", () => {
    expect(errorDetail({ code: "handle_taken", message: "taken" })).toEqual({ code: "handle_taken", message: "taken" });
  });

  it("reads FastAPI's request validation as one validation error", () => {
    const detail = [{ loc: ["body", "slug"], msg: "String should match pattern" }, { loc: ["body", "title"], msg: "Field required" }];
    expect(errorDetail(detail)).toEqual({ code: "validation", message: "String should match pattern; Field required" });
  });

  it("takes a bare string as the message and nothing as empty", () => {
    expect(errorDetail("Not Found")).toEqual({ message: "Not Found" });
    expect(errorDetail(undefined)).toEqual({ message: "" });
  });
});
