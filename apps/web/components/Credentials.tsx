"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useRef, useState, type FormEvent } from "react";

import { clientApi } from "@/lib/client-api";

import { useFieldError } from "./FieldError";
import { useApiError } from "./useApiError";
import { ConfirmAction } from "./ConfirmAction";
import { Icon } from "./Icon";
import { SubmitButton } from "./SubmitButton";

export type Credential = { id: string; host: string; username: string; label: string | null; created_at: string; last_used_at: string | null; brains: number };

export const EXTERNAL_HOSTS = ["docker.io", "ghcr.io"] as const;

export function Credentials({ initial }: { initial: Credential[] }) {
  const t = useTranslations("Registries");
  const apiError = useApiError();
  const format = useFormatter();
  const [rows, setRows] = useState(initial);
  const [host, setHost] = useState<string>(EXTERNAL_HOSTS[0]);
  const [username, setUsername] = useState("");
  const [token, setToken] = useState("");
  const [label, setLabel] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ id: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useFieldError(formError);
  const row = useFieldError(rowError?.message ?? null);
  const te = useTranslations("Errors");
  const [listError, setListError] = useState<string | null>(null);
  const list = useFieldError(listError);
  // where the focus goes once a confirmed removal took its row away: the list itself, which announces what changed
  const listRef = useRef<HTMLDivElement>(null);
  const focusList = () => listRef.current?.focus();

  /** The list again after a change. A failure here is the refresh's, not the change's: the change went through. */
  async function reload() {
    setListError(null);
    try {
      setRows(await clientApi<Credential[]>("/me/registry-credentials"));
    } catch {
      setListError(te("reloadFailed"));
    }
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setFormError(null);
    setRowError(null);
    try {
      await clientApi("/me/registry-credentials", { method: "POST", body: JSON.stringify({ host, username, token, label: label || null }) });
      setUsername("");
      setToken("");
      setLabel("");
      await reload();
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setFormError(null);
    setRowError(null);
    try {
      await clientApi(`/me/registry-credentials/${id}`, { method: "DELETE" });
      await reload();
    } catch (err) {
      setRowError({ id, message: apiError(err) });
      throw err;
    }
  }

  return (
    <>
      <div aria-live="polite" ref={listRef} tabIndex={-1}>
        {rows.length === 0 ? (
          <div className="emptyrow">
            <p>{t("none")}</p>
          </div>
        ) : (
          <ul className="items rise">
            {rows.map((c) => (
              <li key={c.id}>
                <span className="name">
                  <b>{c.label ?? c.host}</b>{" "}
                  <span className="mono muted">
                    {c.host} · {c.username}
                  </span>
                  <span className="detail">
                    {format.dateTime(new Date(c.created_at), { dateStyle: "medium" })}
                    {c.last_used_at ? ` · ${t("lastUsed")} ${format.relativeTime(new Date(c.last_used_at))}` : ""} · {t("usedBy", { n: c.brains })}
                  </span>
                </span>
                <ConfirmAction
                  label={t("remove")}
                  labelNamed={t("removeNamed", { host: c.label ?? c.host })}
                  why={t("removeWhy", { n: c.brains, host: c.host })}
                  confirmLabel={t("removeConfirm")}
                  busyLabel={t("removing")}
                  onConfirm={() => remove(c.id)}
                  focusAfter={focusList}
                />
                {rowError?.id === c.id ? row.alert : null}
              </li>
            ))}
          </ul>
        )}
      </div>
      {list.alert}
      <form className="form" onSubmit={add}>
        <h3>{t("addTitle")}</h3>
        <label className="field short">
          <span>{t("host")}</span>
          <span className="sel wide">
            <select name="host" value={host} onChange={(e) => setHost(e.target.value)}>
              {EXTERNAL_HOSTS.map((h) => (
                <option key={h} value={h}>
                  {h}
                </option>
              ))}
            </select>
            <Icon name="down" size={13} />
          </span>
        </label>
        <label className="field short">
          <span>{t("username")}</span>
          <input type="text" className="mono" name="username" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" required maxLength={200} />
        </label>
        <label className="field">
          <span>{t("token")}</span>
          <input type="password" className="input mono" name="token" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" required maxLength={4000} {...form.invalid} />
          <span className="desc">{t("tokenHint")}</span>
        </label>
        {form.alert}
        <label className="field short">
          <span>{t("label")}</span>
          <input type="text" name="label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder={t("labelPlaceholder")} maxLength={100} />
        </label>
        <div className="formrow">
          <SubmitButton label={t("add")} busyLabel={t("saving")} loading={t("loading")} busy={busy} disabled={!username || !token} />
        </div>
      </form>
    </>
  );
}
