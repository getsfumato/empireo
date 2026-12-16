import type { ReactNode } from "react";

import type { SourceMode } from "@/lib/source";

import { Icon } from "./Icon";

/** The canonical blob in its reading box. Markdown stays characters: nothing here parses it. */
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
  if (mode === "text" && text !== null) {
    return (
      <div className="box source">
        <pre className="sourceview">{text}</pre>
      </div>
    );
  }
  if (mode === "image") {
    return (
      <div className="box source">
        {/* The bytes are the brain's blob. next/image would rewrite that URL. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={href} alt={alt} />
      </div>
    );
  }
  if (mode === "pdf") {
    return (
      <div className="box source">
        <object data={href} type="application/pdf" aria-label={alt}>
          <a href={href} target="_blank" rel="noopener">
            {fallback}
          </a>
        </object>
      </div>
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
    <>
      <div className="cite">
        <Icon name="doc" size={20} />
        <span>
          {fileNote ? <span className="note">{fileNote}</span> : null}
          <span>
            <a className="more" href={href} {...(download ? { download: "" } : { target: "_blank", rel: "noopener" })}>
              {openLabel}
              <Icon name={download ? "download" : "right"} size={13} />
            </a>{" "}
            <span className="muted">
              {mediaType}
              {detail}
            </span>
          </span>
          {blob}
        </span>
      </div>
      <CanonicalSource mode={mode} href={href} text={text} alt={alt} fallback={openLabel} />
    </>
  );
}
