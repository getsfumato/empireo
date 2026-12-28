import { useTranslations } from "next-intl";

import type { BrainOut } from "@/lib/api";

import { Icon } from "./Icon";

/** For who can push: that the registry refuses pushes because the owner's storage is full, or that the brain has more
 * branches than the plan includes. Nothing when there is room. */
export function HoldingNote({ holding }: { holding?: BrainOut["holding"] }) {
  const t = useTranslations("Holding");
  if (!holding) return null;
  const { branches, branch_limit: limit, storage_full: full } = holding;
  return (
    <>
      {full ? (
        <div className="notice alert">
          <Icon name="warn" size={16} />
          <b>{t("full")}</b>
          <p>{t("fullWhy")}</p>
        </div>
      ) : null}
      {limit !== null && branches > limit ? (
        <div className="notice">
          <Icon name="branch" size={16} />
          <b>{t("branches", { branches, limit })}</b>
          <p>{t("branchesWhy")}</p>
        </div>
      ) : null}
    </>
  );
}
