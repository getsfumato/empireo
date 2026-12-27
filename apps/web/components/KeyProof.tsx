"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { clientApi } from "@/lib/client-api";

import { CopyCommand } from "./CopyCommand";
import { useFieldError } from "./FieldError";
import type { SshKey } from "./SshKeys";
import { SubmitButton } from "./SubmitButton";
import { useApiError } from "./useApiError";

/** The two steps that prove a listed key is yours: run the command, paste the signature it prints. */
export function KeyProof({ id, sshKey, onProved, onCancel }: { id: string; sshKey: SshKey & { proof_command: string }; onProved: (key: SshKey) => void; onCancel: () => void }) {
  const t = useTranslations("Keys");
  const tc = useTranslations("Common");
  const apiError = useApiError();
  const [signature, setSignature] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const field = useFieldError(error);
  const first = useRef<HTMLParagraphElement>(null);
  useEffect(() => first.current?.focus(), []);

  async function prove(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      onProved(await clientApi<SshKey>(`/me/ssh-keys/${sshKey.id}/verify`, { method: "POST", body: JSON.stringify({ signature }) }));
    } catch (err) {
      setError(apiError(err));
      setBusy(false);
    }
  }

  return (
    <form
      id={id}
      className="proof"
      aria-label={t("verifyNamed", { fingerprint: sshKey.fingerprint })}
      onSubmit={prove}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !busy) onCancel();
      }}
    >
      <p ref={first} tabIndex={-1}>
        {t("proofRun")}
      </p>
      <CopyCommand command={sshKey.proof_command} what={t("proofWhat")} />
      <label className="field">
        <span>{t("proofPaste")}</span>
        <textarea
          name="signature"
          className="mono"
          rows={4}
          value={signature}
          onChange={(e) => setSignature(e.target.value)}
          placeholder="-----BEGIN SSH SIGNATURE-----"
          spellCheck={false}
          autoComplete="off"
          required
          {...field.invalid}
        />
      </label>
      {field.alert}
      <div className="formrow">
        <SubmitButton label={t("verify")} busyLabel={t("verifying")} loading={t("loading")} busy={busy} disabled={!signature.trim()} />
        <button className="btn quiet" type="button" onClick={onCancel} disabled={busy}>
          {tc("cancel")}
        </button>
      </div>
    </form>
  );
}
