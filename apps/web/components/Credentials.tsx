"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { clientApi, ClientApiError } from "@/lib/client-api";

import { FieldError, fieldInvalid } from "./FieldError";

export type Credential = { id: string; host: string; username: string; label: string | null; created_at: string; last_used_at: string | null; brains: number };

export const EXTERNAL_HOSTS = ["docker.io", "ghcr.io"] as const;

export function Credentials({ initial }: { initial: Credential[] }) {
  const t = useTranslations("Registries");
  const format = useFormatter();
  const [rows, setRows] = useState(initial);
  const [host, setHost] = useState<string>(EXTERNAL_HOSTS[0]);
  const [username, setUsername] = useState("");
  const [token, setToken] = useState("");
  const [label, setLabel] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const errorId = "credential-token-error";

  async function reload() {
    setRows(await clientApi<Credential[]>("/me/registry-credentials"));
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    setActionError(null);
    try {
      await clientApi("/me/registry-credentials", { method: "POST", body: JSON.stringify({ host, username, token, label: label || null }) });
      setUsername("");
      setToken("");
      setLabel("");
      await reload();
    } catch (err) {
      setFormError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setFormError(null);
    setActionError(null);
    try {
      await clientApi(`/me/registry-credentials/${id}`, { method: "DELETE" });
      await reload();
    } catch (err) {
      setActionError(err instanceof ClientApiError ? err.message : t("failed"));
    }
  }

  return (
    <>
      <div className="list" aria-live="polite">
        {rows.length === 0 ? (
          <p className="muted">{t("none")}</p>
        ) : (
          rows.map((c) => (
            <div className="it" key={c.id}>
              <div>
                <span className="lit">{c.label ?? c.host}</span> <span className="muted">· {c.username}@{c.host}</span>
                <div className="d">
                  {format.dateTime(new Date(c.created_at), { dateStyle: "medium" })}
                  {c.last_used_at ? ` · ${t("lastUsed")} ${format.relativeTime(new Date(c.last_used_at))}` : ""} · {t("usedBy", { n: c.brains })}
                </div>
              </div>
              <button className="btn sm" type="button" onClick={() => remove(c.id)}>
                {t("remove")}
              </button>
            </div>
          ))
        )}
      </div>
      {actionError ? <FieldError id="credential-action-error">{actionError}</FieldError> : null}
      <form className="form" onSubmit={add}>
        <h2 className="sc">{t("addTitle")}</h2>
        <label>
          {t("host")}
          <select name="host" value={host} onChange={(e) => setHost(e.target.value)}>
            {EXTERNAL_HOSTS.map((h) => (
              <option key={h} value={h}>
                {h}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("username")}
          <input name="username" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" required maxLength={200} />
        </label>
        <label>
          {t("token")}
          <input name="token" type="password" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" required maxLength={4000} {...fieldInvalid(formError, errorId)} />
        </label>
        <p className="muted" style={{ fontSize: ".9rem" }}>
          {t("tokenHint")}
        </p>
        <label>
          {t("label")}
          <input name="label" value={label} onChange={(e) => setLabel(e.target.value)} maxLength={100} />
        </label>
        <div className="row">
          <button className="btn primary" type="submit" disabled={busy || !username || !token} aria-busy={busy || undefined}>
            {t("add")}
          </button>
        </div>
        {formError ? <FieldError id={errorId}>{formError}</FieldError> : null}
      </form>
    </>
  );
}
