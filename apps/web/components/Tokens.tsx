"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useCallback, useState, type FormEvent } from "react";

import { clientApi, ClientApiError } from "@/lib/client-api";

import { useFieldError } from "./FieldError";

export type Token = {
  id: string;
  name: string;
  prefix: string;
  client?: string | null;
  scopes: string[];
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  live: boolean;
};

export function Tokens({ initial, handle, registryHost }: { initial: Token[]; handle: string; registryHost: string }) {
  const t = useTranslations("Tokens");
  const format = useFormatter();
  const [tokens, setTokens] = useState<Token[]>(initial);
  const [name, setName] = useState("");
  const [write, setWrite] = useState(true);
  const [minted, setMinted] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ id: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const form = useFieldError(formError);
  const list = useFieldError(listError);
  const row = useFieldError(rowError?.message ?? null);

  const load = useCallback(async () => {
    try {
      setTokens(await clientApi<Token[]>("/me/tokens"));
    } catch (err) {
      setListError(err instanceof ClientApiError ? err.message : t("failed"));
    }
  }, [t]);

  async function create(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError(null);
    setListError(null);
    setRowError(null);
    try {
      const scopes = write ? ["registry:read", "registry:write"] : ["registry:read"];
      const result = await clientApi<Token & { token: string }>("/me/tokens", {
        method: "POST",
        body: JSON.stringify({ name, scopes, expires_in_days: 90 }),
      });
      setMinted(result.token);
      setName("");
      await load();
    } catch (err) {
      setFormError(err instanceof ClientApiError ? err.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(id: string) {
    setFormError(null);
    setListError(null);
    setRowError(null);
    try {
      await clientApi(`/me/tokens/${id}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setRowError({ id, message: err instanceof ClientApiError ? err.message : t("failed") });
    }
  }

  const loginCommand = `vitruvio registry login ${registryHost} --username ${handle} --token-stdin`;

  return (
    <>
      {minted ? (
        <div className="once" role="status">
          <span className="sc muted" style={{ fontSize: ".76rem", letterSpacing: ".04em" }}>
            {t("onceLabel")}
          </span>
          <code className="mono">{minted}</code>
          <p className="muted" style={{ fontSize: ".88rem" }}>
            {t("onceHint")}
          </p>
          <pre className="cmd">
            <code>{`echo '${minted}' | ${loginCommand}`}</code>
          </pre>
        </div>
      ) : null}
      <div className="list" aria-live="polite">
        {tokens.length === 0 ? (
          <p className="muted">{t("none")}</p>
        ) : (
          tokens.map((token) => (
            <div className="it" key={token.id}>
              <div>
                <span className="lit">{token.name}</span>{token.client && <span className="digest"> · {token.client}</span>} <span className="digest">{token.prefix}…</span>
                <div className="d">
                  {token.scopes.join(", ")} · {t("created")} {format.dateTime(new Date(token.created_at), { dateStyle: "medium" })}
                  {token.expires_at ? ` · ${t("expires")} ${format.dateTime(new Date(token.expires_at), { dateStyle: "medium" })}` : ""}
                  {token.last_used_at ? ` · ${t("lastUsed")} ${format.relativeTime(new Date(token.last_used_at))}` : ""}
                  {token.revoked_at ? ` · ${t("revoked")}` : ""}
                </div>
                {rowError?.id === token.id ? row.alert : null}
              </div>
              {token.live ? (
                <button className="btn sm" type="button" onClick={() => revoke(token.id)}>
                  {t("revoke")}
                </button>
              ) : (
                <span className="chip">{t("dead")}</span>
              )}
            </div>
          ))
        )}
      </div>
      {list.alert}
      <form className="form" onSubmit={create}>
        <h2 className="sc">{t("newTitle")}</h2>
        <label>
          {t("name")}
          <input name="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required placeholder={t("namePlaceholder")} {...form.invalid} />
        </label>
        <label className="row" style={{ display: "flex" }}>
          <input type="checkbox" checked={write} onChange={(e) => setWrite(e.target.checked)} /> {t("writeScope")}
        </label>
        <div className="row">
          <button className="btn primary" type="submit" disabled={busy || !name.trim()} aria-busy={busy || undefined}>
            {t("create")}
          </button>
        </div>
        {form.alert}
      </form>
    </>
  );
}
