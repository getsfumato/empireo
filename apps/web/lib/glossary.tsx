import { cloneElement, Fragment, isValidElement, type ReactElement, type ReactNode } from "react";

import { Link } from "@/i18n/navigation";

const termPattern = () => /Merkle root|\bscope\b|\bclaimed\b/g;

const TERM_ID: Record<string, string> = {
  "Merkle root": "merkle-root",
  scope: "scope",
  claimed: "claimed",
};

/** The overview anchor for one of the three glossary terms. The words stay English in both UI languages. */
export function glossaryHref(base: string, word: string): string {
  return `${base}#${TERM_ID[word]}`;
}

function linkString(text: string, base: string): ReactNode {
  const matches = [...text.matchAll(termPattern())];
  if (matches.length === 0) return text;
  const nodes: ReactNode[] = [];
  let last = 0;
  for (const match of matches) {
    const index = match.index ?? 0;
    if (index > last) nodes.push(<Fragment key={`t-${last}`}>{text.slice(last, index)}</Fragment>);
    const word = match[0];
    nodes.push(
      <Link key={`${index}-${word}`} href={glossaryHref(base, word)}>
        {word}
      </Link>,
    );
    last = index + word.length;
  }
  if (last < text.length) nodes.push(<Fragment key={`t-${last}`}>{text.slice(last)}</Fragment>);
  return nodes;
}

/** Link Merkle root, scope and claimed where those words appear. An existing link is left whole. */
export function glossTerms(node: ReactNode, base: string): ReactNode {
  if (typeof node === "string") return linkString(node, base);
  if (typeof node === "number") return node;
  if (Array.isArray(node))
    return node.map((child, index) => <Fragment key={index}>{glossTerms(child, base)}</Fragment>);
  if (!isValidElement(node)) return node;
  const element = node as ReactElement<{ children?: ReactNode; href?: unknown }>;
  if (element.props.href != null || element.props.children == null) return node;
  return cloneElement(element, undefined, glossTerms(element.props.children, base));
}
