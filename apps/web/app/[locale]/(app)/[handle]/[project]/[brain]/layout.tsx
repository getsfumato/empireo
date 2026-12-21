import { auth } from "@clerk/nextjs/server";
import type { Metadata } from "next";
import { setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { BrainHead } from "@/components/BrainHead";
import { AtTagOnly } from "@/components/AtTagOnly";
import { BrainTabs, type TabCounts } from "@/components/BrainTabs";
import { InstallStatus } from "@/components/InstallStatus";
import { apiFetch, type BrainOut, type ProposalOut } from "@/lib/api";
import { canWrite, getBrain } from "@/lib/brains";

/** The tab title names the brain the way the crumbs do, so a row of open brains reads apart. */
export async function generateMetadata({ params }: LayoutProps<"/[locale]/[handle]/[project]/[brain]">): Promise<Metadata> {
  const { handle, project, brain } = await params;
  return { title: `${brain} · ${handle}/${project}` };
}

export default async function BrainLayout({ children, params }: LayoutProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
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
      {/* the layout reads the default tag, so its install only speaks on pages that read that tag */}
      {data.head && data.install && data.install.state !== "ready" ? (
        <AtTagOnly tag={data.install.tag || defaultTag} defaultTag={defaultTag}>
          <div className="installbar">
            <InstallStatus path={apiPath} initial={data.install} canStart={isAuthenticated} />
          </div>
        </AtTagOnly>
      ) : null}
      {children}
    </>
  );
}

/** Every tag's tab counts. The default tag's blocks come from its snapshot, as the overview counts them; another tag's
 * from the module summary of its head. A count nobody reported stays null, so a tab never shows an invented zero. */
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
