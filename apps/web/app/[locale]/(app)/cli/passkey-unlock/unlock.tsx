"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { clientApi } from "@/lib/client-api";

type Options =
  | { mode: "create"; options: PublicKeyCredentialCreationOptionsJSON }
  | { mode: "get"; options: PublicKeyCredentialRequestOptionsJSON; salts: Record<string, string> };

type Review = Options & {
  account: string;
  intent: {
    purpose: "enroll" | "sign" | "recover" | "approve";
    fingerprint: string;
    snapshot?: string;
    scopes?: string[];
    required_scopes?: string[];
    binding?: { code: string; tag: string; repository: string; draft_digest: string; base_digest: string };
  };
};

function handoff() {
  const p = new URLSearchParams(location.hash.slice(1));
  const ticket = p.get("ticket") ?? "";
  const state = p.get("state") ?? "";
  const port = Number(p.get("port"));
  const recipient = p.get("recipient") ?? "";
  if (window.top !== window || !/^[a-f0-9-]{36}$/.test(ticket) || !/^[A-Za-z0-9_-]{43}$/.test(state)
    || !/^[A-Za-z0-9_-]{256,1024}$/.test(recipient) || !Number.isInteger(port) || port < 1024 || port > 65535) throw Error();
  return { ticket, state, port, recipient, path: "/cli/passkeys/" + ticket };
}

function encode(bytes: ArrayBuffer) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes))).replaceAll("+", "-").replaceAll("/", "_").replace(/=+$/, "");
}

function decode(value: string) {
  return Uint8Array.from(atob(value.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0));
}

async function deliver(peer: ReturnType<typeof handoff>, credential: string, prf: BufferSource) {
  const secret = ArrayBuffer.isView(prf)
    ? new Uint8Array(prf.buffer, prf.byteOffset, prf.byteLength)
    : new Uint8Array(prf);
  try {
    if (secret.length !== 32) throw Error();
    const key = await crypto.subtle.importKey("spki", decode(peer.recipient), { name: "RSA-OAEP", hash: "SHA-256" }, false, ["encrypt"]);
    const context = ["vitruvio-passkey-v1", peer.state, peer.ticket, credential].join("/");
    const label = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(context));
    const cipher = await crypto.subtle.encrypt({ name: "RSA-OAEP", label }, key, secret);
    const response = await fetch("http://127.0.0.1:" + peer.port + "/unlock", {
      method: "POST", redirect: "error", credentials: "omit", referrerPolicy: "no-referrer",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ state: peer.state, credential, ciphertext: encode(cipher) }),
      signal: AbortSignal.timeout(6000),
    });
    if (!response.ok) throw Error();
  } finally {
    secret.fill(0);
  }
}

async function unlock(peer: ReturnType<typeof handoff>, review: Review) {
  const verify = peer.path + "/verify";
  let step: Options = review;
  if (step.mode === "create") {
    const publicKey = PublicKeyCredential.parseCreationOptionsFromJSON(step.options);
    const created = await navigator.credentials.create({ publicKey }) as PublicKeyCredential | null;
    if (!created?.getClientExtensionResults().prf?.enabled) return "unsupported";
    const response = created.response as AuthenticatorAttestationResponse;
    step = await clientApi<Options>(verify, { method: "POST", body: JSON.stringify({
      type: "public-key", rawId: encode(created.rawId),
      response: { clientDataJSON: encode(response.clientDataJSON), attestationObject: encode(response.attestationObject) },
    }) });
  }
  if (step.mode !== "get") throw Error();
  const publicKey = PublicKeyCredential.parseRequestOptionsFromJSON(step.options);
  const evalByCredential = Object.fromEntries(Object.entries(step.salts).map(([id, salt]) => [id, { first: decode(salt) }]));
  publicKey.extensions = { prf: { evalByCredential } };
  const assertion = await navigator.credentials.get({ publicKey }) as PublicKeyCredential | null;
  const secret = assertion?.getClientExtensionResults().prf?.results?.first;
  if (!assertion || !secret) return "unsupported";
  try {
    const response = assertion.response as AuthenticatorAssertionResponse;
    const rawId = encode(assertion.rawId);
    // Never serialize the credential object or its extension results.
    const result = await clientApi<{ verified: boolean }>(verify, { method: "POST", body: JSON.stringify({
      type: "public-key", rawId, response: {
        clientDataJSON: encode(response.clientDataJSON), authenticatorData: encode(response.authenticatorData),
        signature: encode(response.signature), userHandle: response.userHandle && encode(response.userHandle),
      },
    }) });
    if (!result.verified) throw Error();
    await deliver(peer, rawId, secret);
    return "done";
  } finally {
    if (ArrayBuffer.isView(secret)) new Uint8Array(secret.buffer, secret.byteOffset, secret.byteLength).fill(0);
    else new Uint8Array(secret).fill(0);
  }
}

export function Unlock() {
  const t = useTranslations("Passkey");
  const [state, setState] = useState<"loading" | "done" | "unsupported" | "error" | "ready">("loading");
  const [view, setView] = useState<{ peer: ReturnType<typeof handoff>; review: Review }>();
  useEffect(() => {
    let active = true;
    async function load() {
      const peer = handoff();
      const review = await clientApi<Review>(peer.path + "/options", { method: "POST" });
      if (active) {
        history.replaceState(history.state, "", location.pathname);
        setView({ peer, review });
        setState("ready");
      }
    }
    load().catch(() => { if (active) setState("error"); });
    return () => { active = false; };
  }, []);
  const intent = view?.review.intent;
  const binding = intent?.binding;
  return <section className="panel" style={{ maxWidth: "48rem", margin: "3rem auto", padding: "2rem", overflowWrap: "anywhere" }}>
    <h1 className="title">{t("title")}</h1>
    <p>{t("intro")}</p>
    {view && intent && <>
      <h2>{t(intent.purpose)}</h2>
      <dl>
        <dt>{t("account")}</dt><dd>@{view.review.account}</dd>
        <dt>{t("key")}</dt><dd><code>{intent.fingerprint}</code></dd>
        {binding && <>
          <dt><code>{binding.code}</code></dt><dd>{binding.repository} · {binding.tag}</dd>
          <dt>{t("base")}</dt><dd><code>{binding.base_digest}</code></dd>
          <dt>{t("draft")}</dt><dd><code>{binding.draft_digest}</code></dd>
        </>}
        {intent.snapshot && <>
          <dt>{t("snapshot")}</dt><dd><code>{intent.snapshot}</code></dd>
          <dt>{t("scopes")}</dt><dd>{intent.scopes?.join(", ") || "—"}</dd>
          <dt>{t("required")}</dt><dd>{intent.required_scopes?.join(", ") || "—"}</dd>
        </>}
      </dl>
    </>}
    {state === "ready" ? <button className="btn" type="button" onClick={async () => {
      if (!view) return;
      setState("loading");
      try { setState(await unlock(view.peer, view.review)); } catch { setState("error"); }
    }}>{t("action")}</button> : <p role="status">{t(state)}</p>}
  </section>;
}
