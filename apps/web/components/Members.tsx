"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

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
  const [formError, setFormError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ handle: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const removeButtons = useRef(new Map<string, HTMLButtonElement>());
  const restoreRemove = useRef<string | null>(null);
  const errorId = "member-handle-error";

  useEffect(() => {
    if (pending) confirmRef.current?.focus();
    else if (restoreRemove.current) {
      removeButtons.current.get(restoreRemove.current)?.focus();
      restoreRemove.current = null;
    }
  }, [pending]);

  async function reload() {
    setMembers(await clientApi<Member[]>(`/projects/${owner}/${project}/members`));
    router.refresh();
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    setBusy(true);
    try {
      await clientApi(`/projects/${owner}/${project}/members`, { method: "POST", body: JSON.stringify({ handle, role }) });
      setHandle("");
      await reload();
    } catch (err) {
      setFormError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function remove(member: string) {
    setFormError(null);
    setRowError(null);
    setBusy(true);
    try {
      await clientApi(`/projects/${owner}/${project}/members/${member}`, { method: "DELETE" });
      setPending((current) => (current === member ? null : current));
      await reload();
    } catch (err) {
      setRowError({ handle: member, message: err instanceof ClientApiError ? err.message : t("failed") });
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
              {rowError?.handle === m.handle ? <FieldError id="member-remove-error">{rowError.message}</FieldError> : null}
            </div>
            {isOwner && m.role !== "owner" ? (
              pending === m.handle ? (
                <div className="row">
                  <button
                    ref={confirmRef}
                    className="btn sm"
                    type="button"
                    onClick={() => remove(m.handle)}
                    disabled={busy}
                    aria-busy={busy || undefined}
                    aria-label={t("confirmNamed", { handle: m.handle })}
                  >
                    {t("confirm")}
                  </button>
                  <button
                    className="btn sm"
                    type="button"
                    onClick={() => {
                      restoreRemove.current = m.handle;
                      setPending(null);
                    }}
                    disabled={busy}
                    aria-label={t("cancelNamed", { handle: m.handle })}
                  >
                    {t("cancel")}
                  </button>
                </div>
              ) : (
                <button
                  ref={(node) => {
                    if (node) removeButtons.current.set(m.handle, node);
                    else removeButtons.current.delete(m.handle);
                  }}
                  className="btn sm"
                  type="button"
                  onClick={() => setPending(m.handle)}
                  disabled={busy}
                  aria-label={t("removeNamed", { handle: m.handle })}
                >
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
              {...fieldInvalid(formError, errorId)}
            />
          </label>
          <div className="row">
            <label>
              {t("role")}
              <select name="role" value={role} onChange={(e) => setRole(e.target.value as "reader" | "maintainer")}>
                <option value="reader">reader</option>
                <option value="maintainer">maintainer</option>
              </select>
            </label>
            <button className="btn sm" type="submit" disabled={busy || !handle} aria-busy={busy || undefined}>
              {t("add")}
            </button>
          </div>
          {formError ? <FieldError id={errorId}>{formError}</FieldError> : null}
        </form>
      ) : null}
    </section>
  );
}
