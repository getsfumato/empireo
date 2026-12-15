"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

import { useFieldError } from "./FieldError";

/** OCI repository name grammar, including the length the input already declares. */
const OCI_HANDLE = "[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*";
const OCI_HANDLE_RE = new RegExp(`^${OCI_HANDLE}$`);

function validHandle(value: string) {
  return value.length >= 2 && value.length <= 39 && OCI_HANDLE_RE.test(value);
}

export function OnboardingForm({ suggested, registryHost }: { suggested: string; registryHost: string }) {
  const t = useTranslations("Onboarding");
  const router = useRouter();
  const [handle, setHandle] = useState(suggested);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const moved = useRef(false);
  const field = useFieldError(error);

  useEffect(() => {
    if (!moved.current) return;
    if (confirming) headingRef.current?.focus();
    else inputRef.current?.focus();
  }, [confirming]);

  function review(event: FormEvent) {
    event.preventDefault();
    if (!validHandle(handle)) return;
    setError(null);
    moved.current = true;
    setConfirming(true);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!confirming || !validHandle(handle)) return;
    setBusy(true);
    setError(null);
    try {
      await clientApi("/me/onboarding", { method: "POST", body: JSON.stringify({ handle }) });
      router.push("/projects");
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
      if (err instanceof ClientApiError && (err.status === 409 || err.status === 422)) {
        moved.current = true;
        setConfirming(false);
      }
    }
  }

  if (confirming) {
    return (
      <form className="form" onSubmit={submit}>
        <h2 className="sc" ref={headingRef} tabIndex={-1}>
          {t("confirmTitle")}
        </h2>
        <p className="read">{t("confirmBody")}</p>
        <p className="muted" style={{ fontSize: ".9rem" }}>
          {t("subject")} <code className="mono">empireo.sh/{handle}</code>
        </p>
        <p className="muted" style={{ fontSize: ".9rem" }}>
          {t("namespace")} <code className="mono">{registryHost}/{handle}</code>
        </p>
        {field.alert}
        <div className="row">
          <button className="btn primary" type="submit" disabled={busy} aria-busy={busy || undefined}>
            {t("confirm")}
          </button>
          <button
            className="btn"
            type="button"
            disabled={busy}
            onClick={() => {
              moved.current = true;
              setConfirming(false);
            }}
          >
            {t("back")}
          </button>
        </div>
      </form>
    );
  }

  return (
    <form className="form" onSubmit={review}>
      <label>
        {t("handle")}
        <input
          ref={inputRef}
          name="handle"
          value={handle}
          onChange={(e) => {
            setHandle(e.target.value.toLowerCase());
            setError(null);
          }}
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          title={t("pattern")}
          required
          minLength={2}
          maxLength={39}
          pattern={OCI_HANDLE}
          {...field.invalid}
        />
      </label>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("rule")} <code>empireo.sh/{handle || "…"}</code>
      </p>
      {field.alert}
      <div className="row">
        <button className="btn primary" type="submit" disabled={busy || !validHandle(handle)}>
          {t("submit")}
        </button>
      </div>
    </form>
  );
}
