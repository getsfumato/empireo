import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainRow } from "@/components/BrainRow";
import type { Credential } from "@/components/Credentials";
import { LinkBrainForm } from "@/components/LinkBrainForm";
import { Members, type Member } from "@/components/Members";
import { NewBrainForm } from "@/components/NewBrainForm";
import { Runhead } from "@/components/Runhead";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { canWrite, getProject } from "@/lib/brains";

const REGISTRY_HOST = process.env.NEXT_PUBLIC_EMPIREO_REGISTRY_HOST ?? "localhost:5050";

/** A project: its brains, and for members the form that registers a new one and the member list. */

export async function generateMetadata({ params }: PageProps<"/[locale]/[handle]/[project]">): Promise<Metadata> {
  const { handle, project } = await params;
  return { title: `${project} · ${handle}` };
}

export default async function ProjectPage({ params }: PageProps<"/[locale]/[handle]/[project]">) {
  const { locale, handle, project } = await params;
  setRequestLocale(locale);
  const p = await getProject(handle, project);
  const t = await getTranslations("Project");
  const members = p.role ? await apiFetch<Member[]>(`/projects/${handle}/${project}/members`) : [];
  const credentials = canWrite(p.role) ? await apiFetch<Credential[]>("/me/registry-credentials") : [];

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="FIRENZE" plate="flags" />
      </div>
      <div className="text">
        <div className="entry">
          <div className="titleline">
            <h1>
              <Link href={`/${p.owner}`} className="muted" style={{ fontWeight: 400 }}>
                {p.owner}
              </Link>{" "}
              <span className="muted">/</span> {p.name}
            </h1>
          </div>
          {p.description ? <p className="read">{p.description}</p> : null}
        </div>
        <div className="projects">
          <div className="project">
            <header>
              <h2>{t("brains")}</h2>
              <span className="spacer" />
              <span className="muted">
                {p.brains.length} {t("brainsCount")}
              </span>
            </header>
            {p.brains.map((b) => (
              <BrainRow key={b.id} owner={p.owner} project={p.slug} brain={b} />
            ))}
            {p.brains.length === 0 ? <div className="brainrow muted">{t("noBrains")}</div> : null}
          </div>
        </div>
        {canWrite(p.role) ? <NewBrainForm canPublish={p.role === "owner"} owner={p.owner} project={p.slug} registryHost={REGISTRY_HOST} /> : null}
        {canWrite(p.role) ? <LinkBrainForm canPublish={p.role === "owner"} owner={p.owner} project={p.slug} credentials={credentials} /> : null}
      </div>
      <aside className="gloss">
        {p.role ? <Members owner={p.owner} project={p.slug} initial={members} isOwner={p.role === "owner"} /> : null}
        <section>
          <h2 className="sc">{t("registry")}</h2>
          <p className="muted" style={{ overflowWrap: "anywhere" }}>
            <span className="mono">
              {REGISTRY_HOST}/{p.owner}/{p.slug}-&lt;brain&gt;
            </span>
          </p>
        </section>
      </aside>
    </main>
  );
}
