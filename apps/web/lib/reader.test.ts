import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/api", () => {
  class ApiError extends Error {
    constructor(
      public status: number,
      public body: unknown,
    ) {
      super(`api ${status}`);
    }
  }
  return { ApiError, apiFetchText: vi.fn(), apiFetch: vi.fn() };
});

import { ApiError, apiFetch, apiFetchText } from "@/lib/api";
import { INLINE_TEXT_BYTES } from "@/lib/source";

import { readSourceText, search, SearchUnavailable } from "./reader";

const fetchText = vi.mocked(apiFetchText);

beforeEach(() => {
  fetchText.mockReset();
});

describe("readSourceText", () => {
  it("does not fetch a payload that is already over the inline limit", async () => {
    await expect(readSourceText("/b/a/p/brain/content/sha256:ab", INLINE_TEXT_BYTES + 1)).resolves.toBeNull();
    expect(fetchText).not.toHaveBeenCalled();
  });

  it("returns the text the content route already capped", async () => {
    fetchText.mockResolvedValue("hello");
    await expect(readSourceText("/content", INLINE_TEXT_BYTES)).resolves.toBe("hello");
    expect(fetchText).toHaveBeenCalledWith("/content", INLINE_TEXT_BYTES);
    fetchText.mockResolvedValue(null);
    await expect(readSourceText("/content", null)).resolves.toBeNull();
  });

  it("keeps the download when the fetch is not ok", async () => {
    fetchText.mockRejectedValue(new ApiError(409, { detail: { code: "not_installed", state: "absent" } }));
    await expect(readSourceText("/content", null)).resolves.toBeNull();
    fetchText.mockRejectedValue(new ApiError(500, null));
    await expect(readSourceText("/content", null)).resolves.toBeNull();
  });
});

describe("search", () => {
  const fail = (detail: object) => vi.mocked(apiFetch).mockRejectedValue(new ApiError(503, { detail }));

  it("tells a deployment without search from a search that failed", async () => {
    fail({ code: "RUNTIME_UNAVAILABLE" });
    await expect(search("/b/a/p/brain", "x")).rejects.toBeInstanceOf(SearchUnavailable);
    fail({ code: "RUNTIME_UNAVAILABLE", retryable: true });
    await expect(search("/b/a/p/brain", "x")).rejects.toBeInstanceOf(ApiError);
  });
});
