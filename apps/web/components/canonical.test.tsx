/** @vitest-environment jsdom */
import { readFileSync } from "node:fs";
import path from "node:path";

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { INLINE_TEXT_BYTES, isBlobDigest, sourceMode } from "@/lib/source";

import { CanonicalReading } from "./CanonicalSource";

const fixtureDir = path.resolve(process.cwd(), "../../design/fixtures/simulacion");
const markdown = readFileSync(path.join(fixtureDir, "canonical-tp2-prueba-escritorio.md"), "utf8");
const blocks = JSON.parse(readFileSync(path.join(fixtureDir, "inspect-blocks-canonical.json"), "utf8")) as {
  data: { rows: { title: string; media_type: string; blob: string; size: number }[] };
};
const png = blocks.data.rows.find((row) => row.media_type === "image/png");

afterEach(cleanup);

function show(
  mode: "text" | "image" | "pdf" | "file",
  href: string,
  text: string | null,
  alt: string,
  mediaType: string,
  openLabel: string,
  fileNote: string | null = null,
) {
  render(
    <CanonicalReading mode={mode} href={href} text={text} alt={alt} openLabel={openLabel} fileNote={fileNote} mediaType={mediaType} detail="" blob={null} />,
  );
}

describe("canonical source", () => {
  it("shows markdown as text and a png as an image", () => {
    expect(png).toBeTruthy();
    const text = `${markdown.slice(0, 280)}\n\n**bold**\n<script>alert(1)</script>`;
    show("text", "/api/b/alice/p/brain/content/sha256:abc", text, "tp2", "text/markdown", "Open the source");
    const view = document.querySelector(".source-view");
    expect(view?.textContent).toContain("**bold**");
    expect(view?.textContent).toContain("<script>alert(1)</script>");
    expect(view?.textContent).toContain(markdown.slice(0, 40));
    expect(document.querySelector("script")).toBeNull();
    expect(document.querySelector("strong, b, h1, h2, h3")).toBeNull();
    const cite = document.querySelector(".cite");
    expect(cite).toBeTruthy();
    expect(view).toBeTruthy();
    expect(cite!.compareDocumentPosition(view!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    cleanup();

    const href = `/api/b/alice/facultad/simulacion/content/${png!.blob}?media_type=image%2Fpng`;
    show("image", href, null, png!.title, "image/png", "Open the source");
    const img = document.querySelector("img");
    expect(img?.getAttribute("src")).toBe(href);
    expect(img?.getAttribute("alt")).toBe(png!.title);
  });

  it("offers the download for a binary, an svg, or an oversized text", () => {
    const href = "/api/b/alice/p/brain/content/sha256:" + "ab".repeat(32);
    show("file", href, null, "notes", "application/octet-stream", "Download", "This file cannot be shown here.");
    expect(document.querySelector("img, .source-view, object")).toBeNull();
    const link = screen.getByRole("link", { name: "Download" });
    expect(link.getAttribute("href")).toBe(href);
    expect(link.hasAttribute("download")).toBe(true);
    expect(link.getAttribute("target")).toBeNull();
    expect(document.querySelector(".note")?.textContent).toContain("cannot be shown");
    cleanup();

    expect(sourceMode("text/markdown", INLINE_TEXT_BYTES + 1)).toBe("file");
    expect(sourceMode("text/markdown", INLINE_TEXT_BYTES)).toBe("text");
    expect(sourceMode("application/pdf", 10)).toBe("pdf");
    expect(sourceMode("IMAGE/PNG", 10)).toBe("image");
    expect(sourceMode("image/svg+xml", 10)).toBe("file");
    expect(sourceMode("image/avif", 10)).toBe("file");
    expect(sourceMode("text/html", 10)).toBe("file");
    expect(sourceMode("Text/Markdown", 20)).toBe("text");
    expect(sourceMode("text/markdown; charset=utf-8", 20)).toBe("text");
    expect(sourceMode("text/plain", INLINE_TEXT_BYTES)).toBe("text");
    expect(isBlobDigest("sha256:" + "ab".repeat(32))).toBe(true);
    expect(isBlobDigest("../me/tokens")).toBe(false);
    expect(isBlobDigest("../../me/tokens")).toBe(false);
    show("file", href, null, "notes", "text/markdown", "Download");
    expect(document.querySelector(".source-view")).toBeNull();
    expect(screen.getByRole("link", { name: "Download" }).getAttribute("href")).toBe(href);
  });

  it("gives a pdf a fallback link", () => {
    const href = "/api/b/alice/p/brain/content/sha256:" + "cd".repeat(32);
    show("pdf", href, null, "tp2", "application/pdf", "Open the source");
    const object = document.querySelector("object");
    expect(object?.getAttribute("data")).toBe(href);
    expect(object?.querySelector("a")?.getAttribute("href")).toBe(href);
    expect(object?.querySelector("a")?.textContent).toBe("Open the source");
  });
});
