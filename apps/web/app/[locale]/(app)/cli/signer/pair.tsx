"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { clientApi } from "@/lib/client-api";

export function Pair({ handle }: { handle: string }) {
  const t = useTranslations("SignerPair");
  const [state, setState] = useState<"ready" | "busy" | "done" | "error">("ready");
  return <section className="panel" style={{ maxWidth: "36rem", margin: "3rem auto", padding: "2rem" }}>
    <h1 className="title">{t("title")}</h1>
    <p>{t("summary", { handle })}</p>
    {state === "done" ? <p role="status">{t("done")}</p> :
      <form method="post" className="form" onSubmit={async event => {
        event.preventDefault();
        const code = String(new FormData(event.currentTarget).get("code")).trim().toUpperCase();
        setState("busy");
        try {
          await clientApi("/cli/signer/confirm", { method: "POST", body: JSON.stringify({ code }) });
          setState("done");
        } catch { setState("error"); }
      }}>
        <label className="field">{t("code")}
          <input required name="code" className="mono" pattern="[0-9A-Fa-f]{20}" maxLength={20} autoComplete="off" spellCheck={false} />
        </label>
        <button className="btn" disabled={state === "busy"}>{t("confirm")}</button>
        {state === "error" && <p role="alert">{t("error")}</p>}
      </form>}
  </section>;
}
