import { cloneElement, Fragment, isValidElement, type ReactElement, type ReactNode } from "react";

import { Link } from "@/i18n/navigation";

/** Overview anchors for the three glossary terms. The words stay English in both UI languages. */
export const GLOSSARY_IDS = {
  merkleRoot: "merkle-root",
  scope: "scope",
  claimed: "claimed",
} as const;

export type GlossaryId = (typeof GLOSSARY_IDS)[keyof typeof GLOSSARY_IDS];

/** Case-sensitive and English-only. "Scope" at the start of a sentence is not linked, and a translated word is not either. */
const termPattern = () => /Merkle root|\bscope\b|\bclaimed\b/g;

const TERM_ID: Record<string, GlossaryId> = {
  "Merkle root": GLOSSARY_IDS.merkleRoot,
  scope: GLOSSARY_IDS.scope,
  claimed: GLOSSARY_IDS.claimed,
};

/** The overview path plus the anchor. Unknown words return null, never `#undefined`. */
export function glossaryHref(base: string, word: string): string | null {
  const id = TERM_ID[word];
  if (!id) return null;
  return `${base}#${id}`;
}

/** A glossary annotation. On the overview it is a plain hash anchor; elsewhere it is a locale-aware link to that anchor. */
export function GlossAnchor({
  id,
  hrefBase,
  samePage = false,
  className,
  children,
}: {
  id: GlossaryId;
  hrefBase?: string;
  samePage?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const classNames = className ? `gloss-link ${className}` : "gloss-link";
  if (samePage) {
    return (
      <a className={classNames} href={`#${id}`}>
        {children}
      </a>
    );
  }
  return (
    <Link className={classNames} href={`${hrefBase ?? ""}#${id}`}>
      {children}
    </Link>
  );
}

function TermLink({ word, base, samePage }: { word: string; base: string; samePage: boolean }) {
  const id = TERM_ID[word];
  if (!id) return word;
  return (
    <GlossAnchor id={id} hrefBase={base} samePage={samePage}>
      {word}
    </GlossAnchor>
  );
}

function linkString(text: string, base: string, samePage: boolean): ReactNode {
  const matches = [...text.matchAll(termPattern())];
  if (matches.length === 0) return text;
  const nodes: ReactNode[] = [];
  let last = 0;
  for (const match of matches) {
    const index = match.index ?? 0;
    if (index > last) nodes.push(<Fragment key={`t-${last}`}>{text.slice(last, index)}</Fragment>);
    const word = match[0];
    nodes.push(<TermLink key={`${index}-${word}`} word={word} base={base} samePage={samePage} />);
    last = index + word.length;
  }
  if (last < text.length) nodes.push(<Fragment key={`t-${last}`}>{text.slice(last)}</Fragment>);
  return nodes;
}

/** Link Merkle root, scope and claimed where those words appear. An existing link is left whole.
 * `samePage` uses a hash anchor so the overview does not navigate to itself. */
export function glossTerms(node: ReactNode, base: string, samePage = false): ReactNode {
  if (typeof node === "string") return linkString(node, base, samePage);
  if (typeof node === "number") return node;
  if (Array.isArray(node))
    return node.map((child, index) => <Fragment key={index}>{glossTerms(child, base, samePage)}</Fragment>);
  if (!isValidElement(node)) return node;
  const element = node as ReactElement<{ children?: ReactNode; href?: unknown }>;
  if (element.props.href != null || element.props.children == null) return node;
  return cloneElement(element, undefined, glossTerms(element.props.children, base, samePage));
}
