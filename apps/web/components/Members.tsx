"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError, fieldInvalid } from "./FieldError";

export type Member = { handle: string; role: string; display_name: string | null; avatar_url: string | null };

export function Members({ owner, project, initial, isOwner }: { owner: string; project: string; initial: Member[]; isOwner: boolean }) {
  const t = useTranslations("Members");
  const router = useRouter();
  const [members, setMembers] = useState(initial);
  const [handle, setHandle] = useState("");
  const [role, setRole] = useState<"reader" | "maintainer">("reader");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const errorId = "member-handle-error";

  async function reload() {
    setMembers(await clientApi<Member[]>(`/projects/${owner}/${project}/members`));
    router.refresh();
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await clientApi(`/projects/${owner}/${project}/members`, { method: "POST", body: JSON.stringify({ handle, role }) });
      setHandle("");
      await reload();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function remove(member: string) {
    setError(null);
    setBusy(true);
    try {
      await clientApi(`/projects/${owner}/${project}/members/${member}`, { method: "DELETE" });
      setPending(null);
      await reload();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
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
              pending === m.handle ? (
                <div className="row" style={{ display: "flex", gap: ".4rem" }}>
                  <button className="btn sm" type="button" onClick={() => remove(m.handle)} disabled={busy} aria-busy={busy || undefined}>
                    {t("confirm")}
                  </button>
                  <button className="btn sm" type="button" onClick={() => setPending(null)} disabled={busy}>
                    {t("cancel")}
                  </button>
                </div>
              ) : (
                <button className="btn sm" type="button" onClick={() => setPending(m.handle)}>
                  {t("remove")}
                </button>
              )
            ) : null}
          </div>
        ))}
      </div>
      {isOwner ? (
        <form className="form" onSubmit={add} style={{ marginTop: ".8rem" }}>
          <label>
            {t("handle")}
            <input
              name="handle"
              value={handle}
              onChange={(e) => setHandle(e.target.value.toLowerCase())}
              maxLength={39}
              required
              {...fieldInvalid(error, errorId)}
            />
          </label>
          <div className="row">
            <select name="role" value={role} onChange={(e) => setRole(e.target.value as "reader" | "maintainer")}>
              <option value="reader">reader</option>
              <option value="maintainer">maintainer</option>
            </select>
            <button className="btn sm" type="submit" disabled={busy || !handle} aria-busy={busy || undefined}>
              {t("add")}
            </button>
          </div>
          {error ? <FieldError id={errorId}>{error}</FieldError> : null}
        </form>
      ) : null}
    </section>
  );
}
