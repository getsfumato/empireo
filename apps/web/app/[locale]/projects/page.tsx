import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";

import { BrainRow } from "@/components/BrainRow";
import { Icon } from "@/components/Icon";
import { Runhead } from "@/components/Runhead";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/i18n/routing";
import { apiFetch, type ProjectOut } from "@/lib/api";
import { requireOnboarded } from "@/lib/session";

/** The dashboard: every project the user owns or belongs to, each with its brains and their heads. */

export async function generateMetadata({ params }: PageProps<"/[locale]/projects">): Promise<Metadata> {
  const { locale } = await params;
  return { title: (await getTranslations({ locale, namespace: "Projects" }))("title") };
}

export default async function ProjectsPage({ params }: PageProps<"/[locale]/projects">) {
  const { locale } = await params;
  setRequestLocale(locale);
  const me = await requireOnboarded(locale as Locale);
  const t = await getTranslations("Projects");
  const projects = await apiFetch<ProjectOut[]>("/projects");

  return (
    <main id="main" className="folio">
      <div className="margin">
        <Runhead head="PARADISO · II · LUNA" plate="flags" />
      </div>
      <div className="text">
        <div className="entry">
          <h1>{t("title")}</h1>
        </div>
        <div className="rowtools">
          <Link className="btn primary" href="/new/project">
            <Icon name="plus" /> {t("newProject")}
          </Link>
        </div>
        {projects.length === 0 ? (
          <div className="empty">
            <h2 className="sc">{t("emptyTitle")}</h2>
            <p className="read">{t("emptyBody")}</p>
          </div>
        ) : (
          <div className="projects">
            {projects.map((p) => (
              <div className="project" key={p.id}>
                <header>
                  <h2>
                    <Link href={`/${p.owner}/${p.slug}`}>{p.name}</Link>
                  </h2>
                  <span className="muted">{p.description ?? ""}</span>
                  <span className="spacer" />
                  <span className="muted">
                    {p.brains.length} {t("brains")}
                  </span>
                </header>
                {p.brains.map((b) => (
                  <BrainRow key={b.id} owner={p.owner} project={p.slug} brain={b} />
                ))}
                {p.brains.length === 0 ? <div className="brainrow muted">{t("noBrains")}</div> : null}
              </div>
            ))}
          </div>
        )}
      </div>
      <aside className="gloss">
        <section>
          <h2 className="sc">{t("you")}</h2>
          <p>
            <span className="handle">{me.handle}</span>
            <br />
            <span className="muted">{me.email ?? ""}</span>
          </p>
        </section>
        <section>
          <h2 className="sc">{t("account")}</h2>
          <p>
            <Link href="/settings/keys">{t("keys")}</Link>
            <br />
            <Link href="/settings/tokens">{t("tokens")}</Link>
          </p>
        </section>
      </aside>
    </main>
  );
}
