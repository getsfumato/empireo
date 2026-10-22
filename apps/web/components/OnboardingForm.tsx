"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { useRouter } from "@/i18n/navigation";
import { clientApi, ClientApiError } from "@/lib/client-api";

export function OnboardingForm({ suggested }: { suggested: string }) {
  const t = useTranslations("Onboarding");
  const router = useRouter();
  const [handle, setHandle] = useState(suggested);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await clientApi("/me/onboarding", { method: "POST", body: JSON.stringify({ handle }) });
      router.push("/projects");
      router.refresh();
    } catch (err) {
      setError(err instanceof ClientApiError ? err.message : t("failed"));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <label>
        {t("handle")}
        <input
          name="handle"
          value={handle}
          onChange={(e) => setHandle(e.target.value.toLowerCase())}
          autoComplete="username"
          spellCheck={false}
          required
          minLength={2}
          maxLength={39}
          pattern="[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
        />
      </label>
      <p className="muted" style={{ fontSize: ".9rem" }}>
        {t("rule")} <code>empireo.sh/{handle || "…"}</code>
      </p>
      {error ? <p className="field-error">{error}</p> : null}
      <div className="row">
        <button className="btn primary" type="submit" disabled={busy || handle.length < 2}>
          {t("submit")}
        </button>
      </div>
    </form>
  );
}
