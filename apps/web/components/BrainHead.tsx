import { getTranslations } from "next-intl/server";
import { Suspense, type ReactNode } from "react";

import { Link } from "@/i18n/navigation";
import type { BrainOut } from "@/lib/api";

import { BrainHeadFrame } from "./BrainHeadFrame";
import { Chip } from "./Chip";
import { InstallAction } from "./InstallAction";
import { TagSelect } from "./TagSelect";

/** The head of every page of a brain: where it lives, its name, who can see it, which tag is being read and how to
 * install it; then the tabs. The name is the page's h1 on every tab. */
export async function BrainHead({ data, tabs }: { data: BrainOut; tabs: ReactNode }) {
  const t = await getTranslations("Brain");
  const base = `/${data.owner}/${data.project}/${data.brain.slug}`;
  return (
    <BrainHeadFrame>
      <div className="in">
        <div className="idline">
          <span className="path">
            <span>{data.owner}</span>
            <span className="sep" aria-hidden="true">
              /
            </span>
            <Link href={`/${data.owner}/${data.project}`}>{data.project}</Link>
            <span className="sep" aria-hidden="true">
              /
            </span>
          </span>
          <h1>{data.brain.slug}</h1>
          <Chip icon={data.brain.visibility === "public" ? "globe" : "lock"}>{t(data.brain.visibility)}</Chip>
          {data.brain.provider === "external" ? (
            <Chip kind="mono">
              {t("external")} · {data.brain.repository.split("/")[0]}
            </Chip>
          ) : null}
          {data.head ? (
            <div className="actions">
              <Suspense fallback={null}>
                <TagSelect base={base} defaultTag={data.brain.default_tag} tags={data.tags.map((h) => ({ tag: h.tag, branch: h.branch }))} />
                <InstallAction reference={data.pull_reference} defaultTag={data.brain.default_tag} tags={data.tags.map((h) => h.tag)} />
              </Suspense>
            </div>
          ) : null}
        </div>
        {data.brain.description ? <p className="lead">{data.brain.description}</p> : null}
      </div>
      {tabs}
    </BrainHeadFrame>
  );
}
