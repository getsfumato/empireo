"use client";

import { useLocale, useTranslations } from "next-intl";
import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { useRouter } from "@/i18n/navigation";
import type { InstallOut } from "@/lib/api";
import { kb } from "@/lib/format";
import { clientApi } from "@/lib/client-api";
import { describeFailure } from "@/lib/failures";
import { pollDelay, worthRetrying } from "@/lib/polling";

import { Orbit } from "./brand/Orbit";
import { Icon } from "./Icon";
import { useApiError } from "./useApiError";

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
  const apiError = useApiError();
  const te = useTranslations("Errors");
  const [state, setState] = useState<InstallOut>(initial);
  const started = useRef(false);
  // a retry restarts the polling below; its failure is said in the row instead of being swallowed
  const [retries, setRetries] = useState(0);
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  // the install that was asked for never began
  const [gone, setGone] = useState(false);
  const apiErrorRef = useRef(apiError);
  useEffect(() => {
    apiErrorRef.current = apiError;
  });
  const row = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    const again = () => {
      timer = setTimeout(poll, pollDelay(attempt++));
    };
    // a refusal ends the wait and is said in the row; anything else may pass, so it is asked again
    const failed = (err: unknown) => {
      if (cancelled) return;
      if (worthRetrying(err)) again();
      else setRefused(apiErrorRef.current(err));
    };
    async function poll() {
      try {
        const next = await clientApi<InstallOut>(endpoint);
        if (cancelled) return;
        setState(next);
        if (next.state === "ready") router.refresh();
        else if (next.state === "installing" || next.state === "planned") again();
        // a reader who cannot start it is told that it is not installed, and how to sign in
        else if (canStart && (next.state === "absent" || next.state === "evicted")) setGone(true);
      } catch (err) {
        failed(err);
      }
    }
    async function start() {
      try {
        const next = await clientApi<InstallOut>(endpoint, { method: "POST" });
        if (cancelled) return;
        setState(next);
        if (next.state === "ready") router.refresh();
        else again();
      } catch (err) {
        failed(err);
      }
    }
    if (retries > 0) {
      again();
    } else if ((initial.state === "absent" || initial.state === "evicted") && canStart) {
      // started once per mount; a second run of the effect (StrictMode, or deps that settle) polls instead, so the
      // row follows the install that the first run's request began
      if (started.current) again();
      else {
        started.current = true;
        void start();
      }
    } else if (initial.state === "installing" || initial.state === "planned") {
      again();
    }
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [initial.state, canStart, endpoint, router, retries]);

  if (state.state === "ready") return null;
  const retry = async () => {
    if (retrying) return;
    setRetrying(true);
    setRetryError(null);
    // the row stays failed, with its button, until the API takes the retry
    try {
      const next = await clientApi<InstallOut>(endpoint, { method: "POST" });
      setRefused(null);
      setGone(false);
      setState(next);
      if (next.state === "ready") router.refresh();
      else setRetries((n) => n + 1);
      // installing again, the Retry button is gone: the row, which says so, takes the focus. Ready, the row goes away
      // and the page refreshes; failed again, the button stays and keeps it.
      if (next.state === "installing" || next.state === "planned") row.current?.focus();
    } catch (err) {
      setRetryError(apiError(err));
    } finally {
      setRetrying(false);
    }
  };
  const failed = refused !== null || gone || state.state === "failed";
  const busy = !failed && (state.state === "installing" || state.state === "planned");
  // a failure the API names is said in the reader's language; any other quotes the API, in its own English
  const f = describeFailure("install", state.error);
  const failure =
    f.kind === "known" ? (
      <>
        {te(f.key as never, { message: "" } as never)}
        {f.quote ? (
          <>
            {" "}
            {t("reason")} <span lang="en">{f.quote}</span>
          </>
        ) : null}
      </>
    ) : f.kind === "quoted" ? (
      <>
        {t("reason")} <span lang="en">{f.message}</span>
      </>
    ) : (
      t("failedUnknown")
    );
  return (
    <p className={failed ? "installing bad" : "installing"} role="status" ref={row} tabIndex={-1}>
      {busy ? (
        <span aria-hidden="true">
          <Orbit size={26} label="" />
        </span>
      ) : failed ? (
        <Icon name="x" />
      ) : (
        <Icon name="download" />
      )}
      {busy ? (
        <span>
          {t("installing")}
          {state.fetch_bytes ? ` · ${kb(state.fetch_bytes, locale)}` : ""}
        </span>
      ) : failed ? (
        <span>{retryError ?? refused ?? failure}</span>
      ) : (
        <span>{canStart ? t("starting") : t.rich("absent", { signin: (chunks) => <a href={signInHref}>{chunks}</a> })}</span>
      )}
      {failed && canStart ? (
        <button className="btn sm ghost" type="button" onClick={retry} aria-disabled={retrying || undefined} aria-busy={retrying || undefined}>
          {t("retry")}
        </button>
      ) : null}
    </p>
  );
}
