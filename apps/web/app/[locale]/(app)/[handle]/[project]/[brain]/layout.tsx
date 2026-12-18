import { auth } from "@clerk/nextjs/server";
import type { Metadata } from "next";
import { setRequestLocale } from "next-intl/server";
import { Suspense } from "react";

import { BrainHead } from "@/components/BrainHead";
import { BrainTabs } from "@/components/BrainTabs";
import { InstallStatus } from "@/components/InstallStatus";
import { apiFetch, type ProposalOut } from "@/lib/api";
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
  const tabs = { base, blockCount: data.snapshot?.block_count ?? null, historyCount: data.head?.history_count ?? null, canWrite: canWrite(data.role) };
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
      {data.head && data.install && data.install.state !== "ready" ? (
        <div className="installbar">
          <InstallStatus path={apiPath} initial={data.install} canStart={isAuthenticated} />
        </div>
      ) : null}
      {children}
    </>
  );
}

async function TabsWithProposals({ path, ...tabs }: { path: string; base: string; blockCount: number | null; historyCount: number | null; canWrite: boolean }) {
  const proposals = await apiFetch<ProposalOut[]>(`${path}/proposals?state=open,planning,planned,blocked`).catch(() => []);
  return <BrainTabs {...tabs} openProposals={proposals.length} />;
}
