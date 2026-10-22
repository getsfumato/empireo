import { setRequestLocale } from "next-intl/server";

import { BrainTabs } from "@/components/BrainTabs";
import { canWrite, getBrain } from "@/lib/brains";

export default async function BrainLayout({ children, params }: LayoutProps<"/[locale]/[handle]/[project]/[brain]">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  return (
    <>
      <BrainTabs base={`/${handle}/${project}/${brain}`} historyCount={data.head?.history_count ?? null} canWrite={canWrite(data.role)} />
      {children}
    </>
  );
}
