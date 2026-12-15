import type { ReactNode } from "react";

import type { SourceMode } from "@/lib/source";

import { Icon } from "./Icon";

/** The canonical blob in the text column. Markdown stays characters: nothing here parses it. */
export function CanonicalSource({
  mode,
  href,
  text,
  alt,
  fallback,
}: {
  mode: SourceMode;
  href: string;
  text: string | null;
  alt: string;
  fallback: string;
}) {
  if (mode === "text" && text !== null) return <pre className="source-view">{text}</pre>;
  if (mode === "image") {
    // The bytes are the brain's blob. next/image would rewrite that URL.
    // eslint-disable-next-line @next/next/no-img-element
    return <img className="source-image" src={href} alt={alt} />;
  }
  if (mode === "pdf") {
    return (
      <object className="source-pdf" data={href} type="application/pdf" aria-label={alt}>
        <a href={href} target="_blank" rel="noopener">
          {fallback}
        </a>
      </object>
    );
  }
  return null;
}

/** The citation first, then the reading. A file the page cannot show keeps a download, and no viewer. */
export function CanonicalReading({
  mode,
  href,
  text,
  alt,
  openLabel,
  fileNote,
  mediaType,
  detail,
  blob,
}: {
  mode: SourceMode;
  href: string;
  text: string | null;
  alt: string;
  openLabel: string;
  fileNote: string | null;
  mediaType: string;
  detail: string;
  blob: ReactNode;
}) {
  const download = mode === "file";
  return (
    <div className="canonical">
      <div className="cite">
        <span className="ico">
          <Icon name={mediaType.toLowerCase().startsWith("image/") ? "img" : "doc"} />
        </span>
        <div>
          {fileNote ? <span className="muted note">{fileNote}</span> : null}
          <a href={href} {...(download ? { download: "" } : { target: "_blank", rel: "noopener" })}>
            {openLabel}
          </a>{" "}
          <span className="muted">
            · {mediaType}
            {detail}
          </span>
          {blob}
        </div>
      </div>
      <CanonicalSource mode={mode} href={href} text={text} alt={alt} fallback={openLabel} />
    </div>
  );
}
