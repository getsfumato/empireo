"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

export type Member = { handle: string; role: string; display_name: string | null; avatar_url: string | null };

export function Members({ owner, project, initial, isOwner }: { owner: string; project: string; initial: Member[]; isOwner: boolean }) {
  const t = useTranslations("Members");
  const router = useRouter();
  const [members, setMembers] = useState(initial);
  const [handle, setHandle] = useState("");
  const [role, setRole] = useState<"reader" | "maintainer">("reader");
  const [error, setError] = useState<string | null>(null);

  async function reload() {
    setMembers(await clientApi<Member[]>(`/projects/${owner}/${project}/members`));
    router.refresh();
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await clientApi(`/projects/${owner}/${project}/members`, { method: "POST", body: JSON.stringify({ handle, role }) });
      setHandle("");
      await reload();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
    }
  }

  async function remove(member: string) {
    setError(null);
    try {
      await clientApi(`/projects/${owner}/${project}/members/${member}`, { method: "DELETE" });
      await reload();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
    }
  }

  return (
    <section>
      <h2 className="sc">{t("title")}</h2>
      <div className="list">
        {members.map((m) => (
          <div className="it" key={m.handle}>
            <div>
              <span className="handle">{m.handle}</span> <span className="muted">· {m.role}</span>
            </div>
            {isOwner && m.role !== "owner" ? (
              <button className="btn sm" type="button" onClick={() => remove(m.handle)}>
                {t("remove")}
              </button>
            ) : null}
          </div>
        ))}
      </div>
      {isOwner ? (
        <form className="form" onSubmit={add} style={{ marginTop: ".8rem" }}>
          <div className="row">
            <input name="handle" value={handle} onChange={(e) => setHandle(e.target.value.toLowerCase())} placeholder={t("handle")} maxLength={39} required />
            <select name="role" value={role} onChange={(e) => setRole(e.target.value as "reader" | "maintainer")}>
              <option value="reader">reader</option>
              <option value="maintainer">maintainer</option>
            </select>
            <button className="btn sm" type="submit" disabled={!handle}>
              {t("add")}
            </button>
          </div>
          {error ? <p className="field-error">{error}</p> : null}
        </form>
      ) : null}
    </section>
  );
}
