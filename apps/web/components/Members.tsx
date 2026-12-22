"use client";

import { useTranslations } from "next-intl";
import { useId, useRef, useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { projectApi, seg } from "@/lib/api-path";
import { clientApi } from "@/lib/client-api";

import { ConfirmAction } from "./ConfirmAction";
import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { Icon } from "./Icon";

export type Member = { handle: string; role: string; display_name: string | null; avatar_url: string | null };

export function Members({ owner, project, initial, isOwner }: { owner: string; project: string; initial: Member[]; isOwner: boolean }) {
  const t = useTranslations("Members");
  const apiError = useApiError();
  const router = useRouter();
  const [members, setMembers] = useState(initial);
  const [handle, setHandle] = useState("");
  const [role, setRole] = useState<"reader" | "maintainer">("reader");
  const roleHelp = useId();
  const [formError, setFormError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ handle: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [listError, setListError] = useState<string | null>(null);
  // one removal is asked at a time: opening another row's question withdraws the first
  const [pending, setPending] = useState<string | null>(null);
  const te = useTranslations("Errors");
  // where the focus goes once a removed member's row is gone
  const title = useRef<HTMLHeadingElement>(null);
  const form = useFieldError(formError);
  const removal = useFieldError(rowError?.message ?? null);
  const list = useFieldError(listError);

  /** The members again after a change. A failure here is the refresh's, not the change's: the change went through. */
  async function reload() {
    setListError(null);
    try {
      setMembers(await clientApi<Member[]>(`${projectApi(owner, project)}/members`));
      router.refresh();
    } catch {
      setListError(te("reloadFailed"));
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    setBusy(true);
    try {
      await clientApi(`${projectApi(owner, project)}/members`, { method: "POST", body: JSON.stringify({ handle, role }) });
      setHandle("");
      await reload();
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  /** Removes a member once ConfirmAction has asked; a failure is shown on its row and thrown back to the question. */
  async function remove(member: string) {
    setFormError(null);
    setRowError(null);
    setBusy(true);
    try {
      await clientApi(`${projectApi(owner, project)}/members/${seg(member)}`, { method: "DELETE" });
    } catch (err) {
      setRowError({ handle: member, message: apiError(err) });
      throw err;
    } finally {
      setBusy(false);
    }
    await reload();
  }

  return (
    <section>
      <h2 ref={title} tabIndex={-1}>
        {t("title")}
      </h2>
      <ul className="members">
        {members.map((m) => (
          <li key={m.handle}>
            <span className="avatar sm" aria-hidden="true">
              {m.handle.slice(0, 1).toUpperCase()}
            </span>
            <span className="handle">{m.handle}</span>
            <span className="muted">{t.has(`roles.${m.role}` as never) ? t(`roles.${m.role}` as never) : m.role}</span>
            {isOwner && m.role !== "owner" ? (
              <ConfirmAction
                label={t("remove")}
                labelNamed={t("removeNamed", { handle: m.handle })}
                why={t("removeWhy", { handle: m.handle })}
                confirmLabel={t("confirmNamed", { handle: m.handle })}
                busyLabel={t("removing")}
                onConfirm={() => remove(m.handle)}
                focusAfter={() => title.current?.focus()}
                asking={pending === m.handle}
                onAsking={(now) => setPending((current) => (now ? m.handle : current === m.handle ? null : current))}
              />
            ) : null}
            {rowError?.handle === m.handle ? removal.alert : null}
          </li>
        ))}
      </ul>
      {list.alert}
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
              <select name="role" aria-describedby={roleHelp} value={role} onChange={(e) => setRole(e.target.value as "reader" | "maintainer")}>
                <option value="reader">{t("roles.reader")}</option>
                <option value="maintainer">{t("roles.maintainer")}</option>
              </select>
              <Icon name="down" size={13} />
            </span>
          </label>
          <p className="hint" id={roleHelp}>
            {t(`rolesHelp.${role}`)}
          </p>
          <button className="btn" type="submit" disabled={busy || !handle} aria-busy={busy || undefined}>
            {t("add")}
          </button>
        </form>
      ) : null}
    </section>
  );
}
