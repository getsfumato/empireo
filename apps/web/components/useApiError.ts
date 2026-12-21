"use client";

import { useTranslations } from "next-intl";
import { useCallback } from "react";

import { ClientApiError } from "@/lib/client-api";

/** Turns a failed call into a sentence in the reader's language. A code the API names is translated; one we have no
 * words for says that nothing changed and quotes the API, so the reader still learns what it said; a call that never
 * reached the API says so. Every error says what did not happen. */
export function useApiError() {
  const t = useTranslations("Errors");
  return useCallback(
    (err: unknown): string => {
      if (err instanceof ClientApiError) {
        const code = err.code as Parameters<typeof t>[0];
        // a message may quote what the API said (index_failed names the registry's reasons); the others ignore it
        if (err.code !== "error" && t.has(code)) return t(code, { message: err.message } as never);
        if (err.status === 401) return t("unauthenticated");
        if (err.status >= 500) return t("server");
        return t("unmapped", { message: err.message });
      }
      // given up by our own limit: the API may still be working on it
      if (err instanceof DOMException && err.name === "TimeoutError") return t("timeout");
      return t("network");
    },
    [t],
  );
}
