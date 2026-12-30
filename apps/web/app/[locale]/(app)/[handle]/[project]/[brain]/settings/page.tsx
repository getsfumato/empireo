import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainRegistry } from "@/components/BrainRegistry";
import { BrainSettings } from "@/components/BrainSettings";
import { DeleteBrain } from "@/components/Delete";
import { HoldingNote } from "@/components/HoldingNote";
import type { RegistryOptions } from "@/components/Credentials";
import { apiFetch } from "@/lib/api";
import { canWrite, getBrain } from "@/lib/brains";

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/settings">): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "Brain.tabs" });
  return { title: t("settings") };
}

export default async function BrainSettingsPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/settings">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  if (!canWrite(data.role)) notFound();
  const t = await getTranslations("BrainSettings");
  const options =
    data.brain.provider === "external" ? await apiFetch<RegistryOptions>("/me/registry-credentials/options").catch(() => null) : null;
  return (
    <main id="main" className="forge narrow norail">
      <div className="content">
        <header className="pagehead">
          <div>
            <h2 className="title">{t("title")}</h2>
            <p className="read">{t("lede")}</p>
          </div>
        </header>
        <HoldingNote holding={data.holding} />
        <BrainSettings canPublish={data.role === "owner"} owner={handle} project={project} brain={data.brain} holding={data.holding} ocr={data.ocr} />
        {data.brain.provider === "external" ? (
          <BrainRegistry owner={handle} project={project} brain={data.brain} runtimeEnabled={!!options?.external_runtime_enabled} />
        ) : null}
        {data.role === "owner" ? <DeleteBrain owner={handle} project={project} brain={data.brain} /> : null}
      </div>
    </main>
  );
}
