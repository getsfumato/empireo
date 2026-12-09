import type { ReactNode } from "react";

import type { SourceMode } from "@/lib/source";

import { Icon } from "./Icon";

/** The canonical blob in the text column, beside its citation. Markdown stays characters: nothing here parses it. */
export function CanonicalSource({ mode, href, text, alt }: { mode: SourceMode; href: string; text: string | null; alt: string }) {
  if (mode === "text" && text !== null) return <pre className="source-view">{text}</pre>;
  if (mode === "image") {
    // The bytes are the brain's blob. next/image would rewrite that URL.
    // eslint-disable-next-line @next/next/no-img-element
    return <img className="source-image" src={href} alt={alt} />;
  }
  if (mode === "pdf") {
    return <object className="source-pdf" data={href} type="application/pdf" aria-label={alt} />;
  }
  return null;
}

/** The reading and the citation that points at the same URL. A file the page cannot show keeps that link. */
export function CanonicalReading({
  mode,
  href,
  text,
  alt,
  openLabel,
  mediaType,
  detail,
  blob,
}: {
  mode: SourceMode;
  href: string;
  text: string | null;
  alt: string;
  openLabel: string;
  mediaType: string;
  detail: string;
  blob: ReactNode;
}) {
  return (
    <div className="canonical">
      <CanonicalSource mode={mode} href={href} text={text} alt={alt} />
      <div className="cite">
        <span className="ico">
          <Icon name={mediaType.startsWith("image/") ? "img" : "doc"} />
        </span>
        <div>
          <a href={href} target="_blank" rel="noopener">
            {openLabel}
          </a>{" "}
          <span className="muted">
            · {mediaType}
            {detail}
          </span>
          {blob}
        </div>
      </div>
    </div>
  );
}
