/** @vitest-environment jsdom */
import { readFileSync } from "node:fs";
import path from "node:path";

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { INLINE_TEXT_BYTES, sourceMode } from "@/lib/source";

import { CanonicalReading } from "./CanonicalSource";

const fixtureDir = path.resolve(process.cwd(), "../../design/fixtures/simulacion");
const markdown = readFileSync(path.join(fixtureDir, "canonical-tp2-prueba-escritorio.md"), "utf8");
const blocks = JSON.parse(readFileSync(path.join(fixtureDir, "inspect-blocks-canonical.json"), "utf8")) as {
  data: { rows: { title: string; media_type: string; blob: string; size: number }[] };
};
const png = blocks.data.rows.find((row) => row.media_type === "image/png");

afterEach(cleanup);

function show(mode: "text" | "image" | "pdf" | "file", href: string, text: string | null, alt: string, mediaType: string) {
  render(<CanonicalReading mode={mode} href={href} text={text} alt={alt} openLabel="Open the source" mediaType={mediaType} detail="" blob={null} />);
}

describe("canonical source", () => {
  it("shows markdown as text and a png as an image", () => {
    expect(png).toBeTruthy();
    const text = `${markdown.slice(0, 280)}\n\n**bold**\n<script>alert(1)</script>`;
    show("text", "/api/b/alice/p/brain/content/sha256:abc", text, "tp2", "text/markdown");
    const view = document.querySelector(".source-view");
    expect(view?.textContent).toContain("**bold**");
    expect(view?.textContent).toContain("<script>alert(1)</script>");
    expect(view?.textContent).toContain(markdown.slice(0, 40));
    expect(document.querySelector("script")).toBeNull();
    expect(document.querySelector("strong, b, h1, h2, h3")).toBeNull();
    cleanup();

    const href = `/api/b/alice/facultad/simulacion/content/${png!.blob}?media_type=image%2Fpng`;
    show("image", href, null, png!.title, "image/png");
    const img = document.querySelector("img");
    expect(img?.getAttribute("src")).toBe(href);
    expect(img?.getAttribute("alt")).toBe(png!.title);
  });

  it("offers the download for a binary or an oversized text", () => {
    const href = "/api/b/alice/p/brain/content/sha256:bin";
    show("file", href, null, "notes", "application/octet-stream");
    expect(document.querySelector("img, .source-view, object")).toBeNull();
    expect(screen.getByRole("link", { name: "Open the source" }).getAttribute("href")).toBe(href);
    cleanup();

    expect(sourceMode("text/markdown", INLINE_TEXT_BYTES + 1)).toBe("file");
    show("file", href, null, "notes", "text/markdown");
    expect(document.querySelector(".source-view")).toBeNull();
    expect(screen.getByRole("link", { name: "Open the source" }).getAttribute("href")).toBe(href);
  });
});
