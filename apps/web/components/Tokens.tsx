"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useCallback, useRef, useState, type FormEvent } from "react";

import { clientApi } from "@/lib/client-api";

import { Chip } from "./Chip";
import { ConfirmAction } from "./ConfirmAction";
import { CopyCommand } from "./CopyCommand";
import { useFieldError } from "./FieldError";
import { announceCopy } from "./CopyStatus";
import { useApiError } from "./useApiError";
import { SubmitButton } from "./SubmitButton";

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
  const apiError = useApiError();
  const te = useTranslations("Errors");
  // where the focus goes once a confirmed removal took its row away: the list itself, which announces what changed
  const listRef = useRef<HTMLDivElement>(null);
  const focusList = () => listRef.current?.focus();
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
    } catch {
      // the change itself went through; only the refreshed list did not arrive
      setListError(te("reloadFailed"));
    }
  }, [te]);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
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
      announceCopy(t("onceLabel"));
      setName("");
      await load();
    } catch (err) {
      setFormError(apiError(err));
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
      setRowError({ id, message: apiError(err) });
      throw err;
    }
  }

  const loginCommand = `vitruvio registry login ${registryHost} --username ${handle} --token-stdin`;

  return (
    <>
      {minted ? (
        // announced through the page's one live region (see mint): a live region around the secret would read it aloud
        <section className="once">
          <h3>{t("onceLabel")}</h3>
          <CopyCommand command={minted} what={t("tokenWhat")} />
          <p className="muted">{t("onceHint")}</p>
          <CopyCommand command={loginCommand} what={t("loginWhat")} />
        </section>
      ) : null}
      <div aria-live="polite" ref={listRef} tabIndex={-1}>
        {tokens.length === 0 ? (
          <div className="emptyrow">
            <p>{t("none")}</p>
          </div>
        ) : (
          <ul className="items rise">
            {tokens.map((token) => (
              <li key={token.id}>
                <span className="name">
                  <b>{token.name}</b> <span className="mono muted">{token.prefix}…</span>
                  {token.client ? <span className="muted">{token.client}</span> : null}
                  <span className="detail">
                    {token.scopes.join(" · ")} · {t("created")} {format.dateTime(new Date(token.created_at), { dateStyle: "medium" })}
                    {token.expires_at ? ` · ${t("expires")} ${format.dateTime(new Date(token.expires_at), { dateStyle: "medium" })}` : ""}
                    {token.last_used_at ? ` · ${t("lastUsed")} ${format.relativeTime(new Date(token.last_used_at))}` : ""}
                    {token.revoked_at ? ` · ${t("revoked")}` : ""}
                  </span>
                </span>
                {token.live ? (
                  <ConfirmAction
                    label={t("revoke")}
                    labelNamed={t("revokeNamed", { name: token.name })}
                    why={t("revokeWhy", { prefix: token.prefix })}
                    confirmLabel={t("revokeConfirm")}
                    busyLabel={t("revoking")}
                    onConfirm={() => revoke(token.id)}
                    focusAfter={focusList}
                  />
                ) : (
                  <Chip>{t("dead")}</Chip>
                )}
                {rowError?.id === token.id ? row.alert : null}
              </li>
            ))}
          </ul>
        )}
      </div>
      {list.alert}
      <form className="form" onSubmit={create}>
        <h3>{t("newTitle")}</h3>
        <label className="field short">
          <span>{t("name")}</span>
          <input type="text" name="name" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} required placeholder={t("namePlaceholder")} {...form.invalid} />
        </label>
        {form.alert}
        <label className="check">
          <input type="checkbox" checked={write} onChange={(e) => setWrite(e.target.checked)} />
          <span>
            {t("writeScope")} <code>registry:write</code>
          </span>
        </label>
        <div className="formrow">
          <SubmitButton label={t("create")} busyLabel={t("creating")} loading={t("loading")} busy={busy} disabled={!name.trim()} />
        </div>
      </form>
    </>
  );
}
