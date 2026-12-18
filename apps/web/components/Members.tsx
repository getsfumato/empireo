"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { useFieldError } from "./FieldError";
import { Icon } from "./Icon";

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
  const form = useFieldError(formError);
  const removal = useFieldError(rowError?.message ?? null);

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
      <h2>{t("title")}</h2>
      <ul className="members">
        {members.map((m) => (
          <li key={m.handle} className={pending === m.handle ? "confirming" : undefined}>
            <span className="avatar sm" aria-hidden="true">
              {m.handle.slice(0, 1).toUpperCase()}
            </span>
            <span className="handle">{m.handle}</span>
            <span className="muted">{m.role}</span>
            {isOwner && m.role !== "owner" ? (
              pending === m.handle ? (
                <span className="acts">
                  <button
                    ref={confirmRef}
                    className="btn sm danger"
                    type="button"
                    onClick={() => remove(m.handle)}
                    disabled={busy}
                    aria-busy={busy || undefined}
                    aria-label={t("confirmNamed", { handle: m.handle })}
                  >
                    {t("confirm")}
                  </button>
                  <button
                    className="btn sm quiet"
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
                </span>
              ) : (
                <button
                  ref={(node) => {
                    if (node) removeButtons.current.set(m.handle, node);
                    else removeButtons.current.delete(m.handle);
                  }}
                  className="btn sm quiet"
                  type="button"
                  onClick={() => setPending(m.handle)}
                  aria-label={t("removeNamed", { handle: m.handle })}
                >
                  {t("remove")}
                </button>
              )
            ) : null}
            {rowError?.handle === m.handle ? removal.alert : null}
          </li>
        ))}
      </ul>
      {isOwner ? (
        <form className="form tight" onSubmit={add}>
          <label className="field">
            <span>{t("handle")}</span>
            <input
              type="text"
              className="mono"
              name="handle"
              value={handle}
              onChange={(e) => setHandle(e.target.value.toLowerCase())}
              placeholder={t("handlePlaceholder")}
              maxLength={39}
              required
              {...form.invalid}
            />
          </label>
          {form.alert}
          <label className="field">
            <span>{t("role")}</span>
            <span className="sel wide">
              <select name="role" value={role} onChange={(e) => setRole(e.target.value as "reader" | "maintainer")}>
                <option value="reader">reader</option>
                <option value="maintainer">maintainer</option>
              </select>
              <Icon name="down" size={13} />
            </span>
          </label>
          <button className="btn" type="submit" disabled={busy || !handle} aria-busy={busy || undefined}>
            {t("add")}
          </button>
        </form>
      ) : null}
    </section>
  );
}
