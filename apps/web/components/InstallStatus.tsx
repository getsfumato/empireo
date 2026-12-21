"use client";

import { useLocale, useTranslations } from "next-intl";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { InstallOut } from "@/lib/api";
import { kb } from "@/lib/format";
import { clientApi } from "@/lib/client-api";

import { Orbit } from "./brand/Orbit";
import { Icon } from "./Icon";

/** The install of the head, as a quiet row under the tabs: starts it when a signed-in visitor arrives, polls
 * while it runs, refreshes the page when the brain is ready to be read deeply. `tag` names a tag other than the
 * default one; without it the API installs the default tag. */
export function InstallStatus({ path, tag, initial, canStart }: { path: string; tag?: string; initial: InstallOut; canStart: boolean }) {
  const endpoint = `${path}/install${tag ? `?tag=${encodeURIComponent(tag)}` : ""}`;
  // a reader without a session is sent to sign in and brought back to this very page, tag and all
  const pathname = usePathname();
  const query = useSearchParams().toString();
  const locale = useLocale();
  const signInHref = `/${locale}/sign-in?redirect_url=${encodeURIComponent(query ? `${pathname}?${query}` : pathname)}`;
  const t = useTranslations("Install");
  const router = useRouter();
  const [state, setState] = useState<InstallOut>(initial);
  const started = useRef(false);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function poll() {
      try {
        const next = await clientApi<InstallOut>(endpoint);
        if (cancelled) return;
        setState(next);
        if (next.state === "ready") {
          router.refresh();
          return;
        }
        if (next.state === "installing" || next.state === "planned") timer = setTimeout(poll, 2500);
      } catch {
        if (!cancelled) timer = setTimeout(poll, 5000);
      }
    }
    async function start() {
      try {
        const next = await clientApi<InstallOut>(endpoint, { method: "POST" });
        if (cancelled) return;
        setState(next);
        if (next.state === "ready") router.refresh();
        else timer = setTimeout(poll, 2500);
      } catch {
        if (!cancelled) timer = setTimeout(poll, 5000);
      }
    }
    if ((initial.state === "absent" || initial.state === "evicted") && canStart) {
      // started once per mount; a second run of the effect (StrictMode, or deps that settle) polls instead, so the
      // row follows the install that the first run's request began
      if (started.current) timer = setTimeout(poll, 2500);
      else {
        started.current = true;
        void start();
      }
    } else if (initial.state === "installing" || initial.state === "planned") {
      timer = setTimeout(poll, 2500);
    }
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [initial.state, canStart, endpoint, router]);

  if (state.state === "ready") return null;
  const retry = async () => {
    const next = await clientApi<InstallOut>(endpoint, { method: "POST" });
    setState(next);
    router.refresh();
  };
  const busy = state.state === "installing" || state.state === "planned";
  const failed = state.state === "failed";
  return (
    <p className={failed ? "installing bad" : "installing"} role="status">
      {busy ? <Orbit size={26} label={t("installing")} /> : failed ? <Icon name="x" /> : <Icon name="download" />}
      {busy ? (
        <span>
          {t("installing")}
          {state.fetch_bytes ? ` · ${kb(state.fetch_bytes)}` : ""}
        </span>
      ) : failed ? (
        <span>{state.error?.message || state.error?.code ? `${t("failed")}: ${state.error?.message ?? state.error?.code}` : t("failedUnknown")}</span>
      ) : (
        <span>{canStart ? t("starting") : t.rich("absent", { signin: (chunks) => <a href={signInHref}>{chunks}</a> })}</span>
      )}
      {failed && canStart ? (
        <button className="btn sm ghost" type="button" onClick={retry}>
          {t("retry")}
        </button>
      ) : null}
    </p>
  );
}
