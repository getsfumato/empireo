"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** The short "copied" state of a copy button: each press restarts it, and it is cleared if the button goes away. */
export function useCopied(ms = 1400): [boolean, () => void] {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const flash = useCallback(() => {
    clearTimeout(timer.current);
    setCopied(true);
    timer.current = setTimeout(() => setCopied(false), ms);
  }, [ms]);
  return [copied, flash];
}
