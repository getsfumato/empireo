import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainSettings } from "@/components/BrainSettings";
import { Runhead } from "@/components/Runhead";
import { canWrite, getBrain } from "@/lib/brains";

export default async function BrainSettingsPage({ params }: PageProps<"/[locale]/[handle]/[project]/[brain]/settings">) {
  const { locale, handle, project, brain } = await params;
  setRequestLocale(locale);
  const data = await getBrain(handle, project, brain);
  if (!canWrite(data.role)) notFound();
  const t = await getTranslations("BrainSettings");
  return (
    <main id="main" className="folio two">
      <div className="margin">
        <Runhead head="EDEN" plate="key" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
          <p className="read">{t("lede")}</p>
        </div>
        <BrainSettings canPublish={data.role === "owner"} owner={handle} project={project} brain={data.brain} />
      </div>
    </main>
  );
}
