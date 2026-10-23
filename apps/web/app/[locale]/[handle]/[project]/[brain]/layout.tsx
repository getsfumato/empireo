import { auth } from "@clerk/nextjs/server";
import { setRequestLocale } from "next-intl/server";

import { BrainSearch } from "@/components/BrainSearch";
import { BrainTabs } from "@/components/BrainTabs";
import { InstallStatus } from "@/components/InstallStatus";
import { apiFetch, type ProposalOut } from "@/lib/api";
import { canWrite, getBrain } from "@/lib/brains";

export default async function BrainLayout({ children, params }: LayoutProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  const { isAuthenticated } = await auth();
  const base = `/${handle}/${project}/${brain}`;
  const apiPath = `/b/${handle}/${project}/${brain}`;
  const blocks = data.head ? Object.values(data.head.module_summary).reduce((n, m) => n + (m.block_count ?? 0), 0) : null;
  const open = data.head ? (await apiFetch<ProposalOut[]>(`${apiPath}/proposals?state=open,planning,planned,blocked`).catch(() => [])).length : null;
  return (
    <>
      <BrainTabs base={base} historyCount={data.head?.history_count ?? null} blockCount={blocks} openProposals={open} canWrite={canWrite(data.role)} />
      {data.head ? (
        <div className="underbar">
          <div className="in">
            {data.install && data.install.state !== "ready" ? <InstallStatus path={apiPath} initial={data.install} canStart={isAuthenticated} /> : <span />}
            <BrainSearch action={`/${locale}${base}/search`} />
          </div>
        </div>
      ) : null}
      {children}
    </>
  );
}
