"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, type ComponentProps } from "react";

import { Link } from "@/i18n/navigation";
import { atTag } from "@/lib/format";

type Props = Omit<ComponentProps<typeof Link>, "href"> & { href: string };

/** A link into the brain being read that keeps its ?tag=, for chrome that sits above the brain's pages (the top bar)
 * and so cannot be handed the tag. Before the query is known it renders the bare link. */
export function TaggedLink(props: Props) {
  return (
    <Suspense fallback={<Link {...props} />}>
      <WithTag {...props} />
    </Suspense>
  );
}

function WithTag({ href, ...rest }: Props) {
  const tag = useSearchParams().get("tag") ?? undefined;
  return <Link href={atTag(href, tag)} {...rest} />;
}
