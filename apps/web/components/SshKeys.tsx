"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useCallback, useState, type FormEvent } from "react";

import { clientApi, ClientApiError } from "@/lib/client-api";

import { useFieldError } from "./FieldError";

export type SshKey = {
  id: string;
  fingerprint: string;
  key_type: string;
  public_key: string;
  title: string | null;
  source: string;
  created_at: string;
  verified_at: string | null;
};

export function SshKeys({ initial, githubLogin }: { initial: SshKey[]; githubLogin: string | null }) {
  const t = useTranslations("Keys");
  const format = useFormatter();
  const [keys, setKeys] = useState<SshKey[]>(initial);
  const [publicKey, setPublicKey] = useState("");
  const [title, setTitle] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ id: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useFieldError(formError);
  const list = useFieldError(listError);
  const row = useFieldError(rowError?.message ?? null);

  const load = useCallback(async () => {
    try {
      setKeys(await clientApi<SshKey[]>("/me/ssh-keys"));
    } catch (err) {
      setListError(err instanceof ClientApiError ? err.message : t("failed"));
    }
  }, [t]);

  async function add(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    setListError(null);
    setRowError(null);
    setNotice(null);
    try {
      await clientApi("/me/ssh-keys", { method: "POST", body: JSON.stringify({ public_key: publicKey, title: title || null }) });
      setPublicKey("");
      setTitle("");
      await load();
    } catch (err) {
      setFormError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function importGithub() {
    setBusy(true);
    setFormError(null);
    setListError(null);
    setRowError(null);
    setNotice(null);
    try {
      const result = await clientApi<{ login: string; added: SshKey[]; skipped: number }>("/me/ssh-keys/import-github", {
        method: "POST",
        body: JSON.stringify({ login: githubLogin }),
      });
      setNotice(t("imported", { added: result.added.length, skipped: result.skipped, login: result.login }));
      await load();
    } catch (err) {
      setListError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    setFormError(null);
    setListError(null);
    setRowError(null);
    try {
      await clientApi(`/me/ssh-keys/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setRowError({ id, message: err instanceof ClientApiError ? err.message : t("failed") });
    }
  }

  return (
    <>
      <div className="list" aria-live="polite">
        {keys.length === 0 ? (
          <p className="muted">{t("none")}</p>
        ) : (
          keys.map((key) => (
            <div className="it" key={key.id}>
              <div>
                <span className="lit">{key.title ?? key.key_type}</span>
                <br />
                <span className="digest">
                  <b>{key.fingerprint}</b>
                </span>
                <div className="d">
                  {key.key_type} · {key.source} · {format.dateTime(new Date(key.created_at), { dateStyle: "medium" })}
                </div>
                {rowError?.id === key.id ? row.alert : null}
              </div>
              <button className="btn sm" type="button" onClick={() => remove(key.id)}>
                {t("remove")}
              </button>
            </div>
          ))
        )}
      </div>
      {notice ? <p className="notice" role="status">{notice}</p> : null}
      {list.alert}
      <form className="form" onSubmit={add}>
        <h2 className="sc">{t("addTitle")}</h2>
        <label>
          {t("publicKey")}
          <textarea
            name="public_key"
            value={publicKey}
            onChange={(e) => setPublicKey(e.target.value)}
            placeholder="ssh-ed25519 AAAA… you@machine"
            spellCheck={false}
            required
            {...form.invalid}
          />
        </label>
        <label>
          {t("title")}
          <input name="title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
        </label>
        <div className="row">
          <button className="btn primary" type="submit" disabled={busy || !publicKey.trim()} aria-busy={busy || undefined}>
            {t("add")}
          </button>
          {githubLogin ? (
            <button className="btn" type="button" onClick={importGithub} disabled={busy} aria-busy={busy || undefined}>
              {t("importGithub", { login: githubLogin })}
            </button>
          ) : null}
        </div>
        {form.alert}
      </form>
    </>
  );
}
