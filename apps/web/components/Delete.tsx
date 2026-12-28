"use client";

import { useTranslations } from "next-intl";

import { useRouter } from "@/i18n/navigation";
import type { BrainSummary } from "@/lib/api";
import { brainApi, projectApi } from "@/lib/api-path";
import { clientApi } from "@/lib/client-api";

import { TypedConfirm } from "./TypedConfirm";
import { toast } from "./ui/toast";
import { useApiError } from "./useApiError";

/** Deleting a brain, for its owner. One that lives in another registry is only unlinked: nothing there changes. */
export function DeleteBrain({ owner, project, brain }: { owner: string; project: string; brain: Pick<BrainSummary, "slug" | "provider" | "repository"> }) {
  const t = useTranslations("Delete");
  const apiError = useApiError();
  const router = useRouter();
  const linked = brain.provider === "external";
  const { slug, repository } = brain;
  return (
    <section className="plain">
      <h2>{t(linked ? "unlinkTitle" : "brainTitle")}</h2>
      <p className="muted">{linked ? t("unlinkLede", { repository }) : t("brainLede")}</p>
      <TypedConfirm
        word={slug}
        losses={linked ? [t("losesPage"), t("keepsLinked", { repository })] : [t("losesPage"), t("losesFiles"), t("losesName", { repository }), t("keepsCopies")]}
        open={t(linked ? "unlinkOpen" : "brainOpen")}
        type={t.rich("type", { word: () => <code>{slug}</code> })}
        confirm={t(linked ? "unlinkConfirm" : "brainConfirm")}
        busyLabel={t(linked ? "unlinking" : "deleting")}
        onConfirm={async () => {
          await clientApi<void>(brainApi(owner, project, slug), { method: "DELETE" });
          toast({ title: t(linked ? "unlinked" : "brainDeleted", { name: slug }) });
          router.replace(`/${owner}/${project}`);
          router.refresh();
        }}
        explain={apiError}
      />
    </section>
  );
}

/** Deleting a project with its brains, for its owner. `linked` of them live in another registry, where nothing changes. */
export function DeleteProject({ owner, project, brains, linked, onBusy, disabled }: { owner: string; project: string; brains: number; linked: number; onBusy?: (busy: boolean) => void; disabled?: boolean }) {
  const t = useTranslations("Delete");
  const apiError = useApiError();
  const router = useRouter();
  return (
    <TypedConfirm
      word={project}
      losses={[t("losesBrains", { brains }), ...(brains > linked ? [t("losesFiles"), t("losesNames"), t("keepsCopies")] : []), ...(linked ? [t("keepsLinkedOnes", { linked })] : [])]}
      open={t("projectOpen")}
      type={t.rich("type", { word: () => <code>{project}</code> })}
      confirm={t("projectConfirm")}
      busyLabel={t("deleting")}
      onBusy={onBusy}
      disabled={disabled}
      onConfirm={async () => {
        await clientApi<void>(projectApi(owner, project), { method: "DELETE" });
        toast({ title: t("projectDeleted", { name: project }) });
        router.replace("/");
        router.refresh();
      }}
      explain={apiError}
    />
  );
}
