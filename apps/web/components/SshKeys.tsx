"use client";

import { useFormatter, useTranslations } from "next-intl";
import { useCallback, useRef, useState, type FormEvent } from "react";

import { clientApi } from "@/lib/client-api";

import { TypedConfirm } from "./TypedConfirm";
import { Chip } from "./Chip";
import { ConfirmAction } from "./ConfirmAction";
import { useFieldError } from "./FieldError";
import { KeyProof } from "./KeyProof";
import { useApiError } from "./useApiError";
import { Icon } from "./Icon";
import { SubmitButton } from "./SubmitButton";

export type SshKey = {
  id: string;
  fingerprint: string;
  key_type: string;
  public_key: string;
  title: string | null;
  source: string;
  created_at: string;
  verified_at: string | null;
  passkey_bound?: boolean;
  proof_command: string | null;
};

export function SshKeys({ initial, githubLogin }: { initial: SshKey[]; githubLogin: string | null }) {
  const t = useTranslations("Keys");
  const apiError = useApiError();
  const te = useTranslations("Errors");
  // where the focus goes once a confirmed removal took its row away: the list itself, which announces what changed
  const listRef = useRef<HTMLDivElement>(null);
  const focusList = () => listRef.current?.focus();
  const format = useFormatter();
  const [keys, setKeys] = useState<SshKey[]>(initial);
  const [publicKey, setPublicKey] = useState("");
  const [title, setTitle] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [rowError, setRowError] = useState<{ id: string; message: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState<false | "add" | "import">(false);
  // the one key being proved: a new key opens its own proof, since until then it says nothing
  const [proving, setProving] = useState<string | null>(null);
  const verifyButtons = useRef(new Map<string, HTMLButtonElement>());
  const form = useFieldError(formError);
  const list = useFieldError(listError);
  const row = useFieldError(rowError?.message ?? null);

  const load = useCallback(async () => {
    try {
      setKeys(await clientApi<SshKey[]>("/me/ssh-keys"));
    } catch {
      // the change itself went through; only the refreshed list did not arrive
      setListError(te("reloadFailed"));
    }
  }, [te]);

  async function add(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy("add");
    setFormError(null);
    setListError(null);
    setRowError(null);
    setNotice(null);
    try {
      const added = await clientApi<SshKey>("/me/ssh-keys", { method: "POST", body: JSON.stringify({ public_key: publicKey, title: title || null }) });
      setPublicKey("");
      setTitle("");
      await load();
      if (added.proof_command) setProving(added.id);
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function importGithub() {
    if (busy) return;
    setBusy("import");
    setFormError(null);
    setListError(null);
    setRowError(null);
    setNotice(null);
    try {
      const result = await clientApi<{ login: string; added: SshKey[]; skipped: number }>("/me/ssh-keys/import-github", { method: "POST" });
      setNotice(t("imported", { added: result.added.length, skipped: result.skipped, login: result.login }));
      await load();
    } catch (err) {
      setListError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string, fingerprint?: string) {
    setNotice(null);
    setFormError(null);
    setListError(null);
    setRowError(null);
    try {
      const suffix = fingerprint ? "?destroy_passkeys=" + encodeURIComponent(fingerprint) : "";
      await clientApi(`/me/ssh-keys/${id}${suffix}`, { method: "DELETE" });
      await load();
    } catch (err) {
      setRowError({ id, message: apiError(err) });
      throw err;
    }
  }

  return (
    <>
      <div aria-live="polite" ref={listRef} tabIndex={-1}>
        {keys.length === 0 ? (
          <div className="emptyrow">
            <p>{t("none")}</p>
          </div>
        ) : (
          <ul className="items rise">
            {keys.map((key) => (
              <li key={key.id}>
                <span className="name">
                  <span className="digest">
                    <b>{key.fingerprint}</b>
                  </span>
                  {key.verified_at ? (
                    <Chip kind="ok" icon="check">
                      {t("verified")}
                    </Chip>
                  ) : (
                    <Chip kind="warn">{t("unverified")}</Chip>
                  )}
                  <span className="detail">
                    {key.title ? `${key.title} · ` : ""}
                    {key.key_type} · {key.source} · {format.dateTime(new Date(key.created_at), { dateStyle: "medium" })}
                    {key.verified_at || key.proof_command ? null : <> · {t("unverifiable")}</>}
                  </span>
                </span>
                {key.proof_command ? (
                  <button
                    ref={(el) => {
                      if (el) verifyButtons.current.set(key.id, el);
                      else verifyButtons.current.delete(key.id);
                    }}
                    className="btn sm"
                    type="button"
                    onClick={() => setProving(proving === key.id ? null : key.id)}
                    aria-expanded={proving === key.id}
                    aria-controls={proving === key.id ? `proof-${key.id}` : undefined}
                    aria-label={t("verifyNamed", { fingerprint: key.fingerprint })}
                  >
                    {t("verify")}
                  </button>
                ) : null}
                {key.passkey_bound ? <TypedConfirm
                  word={key.fingerprint}
                  losses={[t("passkeyLoss")]}
                  open={t("removeNamed", { fingerprint: key.fingerprint })}
                  type={t("typeFingerprint", { fingerprint: key.fingerprint })}
                  confirm={t("removeConfirm")}
                  busyLabel={t("removing")}
                  onConfirm={() => remove(key.id, key.fingerprint)}
                  explain={apiError}
                /> : <ConfirmAction
                  label={t("remove")}
                  labelNamed={t("removeNamed", { fingerprint: key.fingerprint })}
                  why={t("removeWhy")}
                  confirmLabel={t("removeConfirm")}
                  busyLabel={t("removing")}
                  onConfirm={() => remove(key.id)}
                  focusAfter={focusList}
                />}
                {rowError?.id === key.id ? row.alert : null}
                {proving === key.id && key.proof_command ? (
                  <KeyProof
                    id={`proof-${key.id}`}
                    sshKey={{ ...key, proof_command: key.proof_command }}
                    onProved={(proved) => {
                      setKeys((all) => all.map((k) => (k.id === proved.id ? proved : k)));
                      // another key's form may be open by now, with a signature in it
                      setProving((open) => (open === proved.id ? null : open));
                      setNotice(t("proved", { fingerprint: proved.fingerprint }));
                      if (!document.activeElement?.closest(`.proof:not(#proof-${proved.id})`)) focusList();
                    }}
                    onCancel={() => {
                      setProving(null);
                      verifyButtons.current.get(key.id)?.focus();
                    }}
                  />
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </div>
      {notice ? (
        <p className="notice" role="status">
          {notice}
        </p>
      ) : null}
      {list.alert}
      <form className="form" onSubmit={add}>
        <h2>{t("addTitle")}</h2>
        <label className="field short">
          <span>{t("title")}</span>
          <input type="text" name="title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder={t("titlePlaceholder")} maxLength={200} />
        </label>
        <label className="field">
          <span>{t("publicKey")}</span>
          <textarea
            name="public_key"
            rows={3}
            value={publicKey}
            onChange={(e) => setPublicKey(e.target.value)}
            placeholder={t("publicKeyPlaceholder")}
            spellCheck={false}
            required
            {...form.invalid}
          />
        </label>
        {form.alert}
        <div className="formrow">
          <SubmitButton label={t("add")} busyLabel={t("adding")} loading={t("loading")} busy={busy === "add"} disabled={!publicKey.trim() || busy === "import"} />
          {githubLogin ? (
            <button className="btn" type="button" onClick={importGithub} disabled={Boolean(busy)} aria-busy={busy === "import" || undefined}>
              <Icon name="github" size={15} />
              <span>{t("importGithub", { login: githubLogin })}</span>
            </button>
          ) : null}
        </div>
      </form>
    </>
  );
}
