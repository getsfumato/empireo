import { auth } from "@clerk/nextjs/server";
import type { Metadata } from "next";
import { setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { BrainHead } from "@/components/BrainHead";
import { BrainTabs, type TabCounts } from "@/components/BrainTabs";
import { InstallBar } from "@/components/InstallBar";
import { brainApi } from "@/lib/api-path";
import { apiFetch, type BrainOut, type ProposalOut } from "@/lib/api";
import { canWrite, getBrain } from "@/lib/brains";

/** The tab title names the page, then the brain the way the crumbs do, so a row of open tabs reads apart. */
export async function generateMetadata({ params }: LayoutProps<"/[locale]/[handle]/[project]/[brain]">): Promise<Metadata> {
  const { handle, project, brain } = await params;
  // named from the address without reading the brain: here the read is not shared with the layout's (measured: two
  // calls per page), and a missing brain's 404 titled after its address costs less than that on every page
  const name = `${brain} · ${handle}/${project}`;
  return { title: { default: name, template: `%s · ${name} · Empireo` } };
}

export default async function BrainLayout({ children, params }: LayoutProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = brainApi(handle, project, brain);
  // the brain is the same cached call the page makes; the open-proposal count streams into the tabs after it
  const [data, { isAuthenticated }] = await Promise.all([getBrain(handle, project, brain), auth()]);
  const defaultTag = data.brain.default_tag;
  const tabs = { base, counts: tabCounts(data), defaultTag, canWrite: canWrite(data.role) };
  return (
    <>
      <BrainHead
        data={data}
        tabs={
          <Suspense fallback={<BrainTabs {...tabs} openProposals={null} />}>
            {data.head ? <TabsWithProposals {...tabs} path={apiPath} /> : <BrainTabs {...tabs} openProposals={null} />}
          </Suspense>
        }
      />
      {/* the layout reads the default tag; the bar swaps in the install of whichever tag the page reads */}
      {data.head ? (
        <Suspense fallback={null}>
          <InstallBar path={apiPath} defaultTag={defaultTag} initial={data.install ?? null} canStart={isAuthenticated} />
        </Suspense>
      ) : null}
      {children}
    </>
  );
}

/** Every tag's tab counts. The default tag's blocks come from its snapshot, as the overview counts them; another tag's
 * from the module summary of its head, which the indexer fills from layer annotations (a layer pushed without one
 * counts 0 there, so such a tag can undercount). A tag with no module counts at all stays null. */
function tabCounts(data: BrainOut): Record<string, TabCounts> {
  const counts: Record<string, TabCounts> = {};
  for (const head of data.tags) {
    const modules = Object.values(head.module_summary ?? {});
    const known = modules.filter((m) => typeof m.block_count === "number");
    counts[head.tag] = { blocks: known.length ? known.reduce((n, m) => n + (m.block_count ?? 0), 0) : null, history: head.history_count };
  }
  if (data.head) counts[data.head.tag] = { blocks: data.snapshot?.block_count ?? counts[data.head.tag]?.blocks ?? null, history: data.head.history_count };
  return counts;
}

async function TabsWithProposals({ path, ...tabs }: { path: string; base: string; counts: Record<string, TabCounts>; defaultTag: string; canWrite: boolean }) {
  const proposals = await apiFetch<ProposalOut[]>(`${path}/proposals?state=open,planning,planned,blocked`).catch(() => []);
  return <BrainTabs {...tabs} openProposals={proposals.length} />;
}
