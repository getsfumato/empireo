"use client";

import { useEffect, useRef, type ComponentProps, type RefObject } from "react";

/** The text field of a GET form that navigates in place. When the address changes, the field takes its value without
 * being replaced, so it keeps the focus, and what was typed after sending is left alone. */
export function QueryInput({ value, inputRef, ...props }: { value: string; inputRef?: RefObject<HTMLInputElement | null> } & Omit<ComponentProps<"input">, "value" | "defaultValue" | "ref">) {
  const own = useRef<HTMLInputElement>(null);
  const ref = inputRef ?? own;
  const typed = useRef(false);
  useEffect(() => {
    const form = ref.current?.form;
    const sent = () => {
      typed.current = false;
    };
    form?.addEventListener("submit", sent);
    return () => form?.removeEventListener("submit", sent);
  }, [ref]);
  const shown = useRef(value);
  useEffect(() => {
    // only a change of address writes: what was typed before the page came alive stays
    if (shown.current === value) return;
    shown.current = value;
    if (ref.current && !typed.current) ref.current.value = value;
  }, [ref, value]);
  return <input ref={ref} type="search" name="q" defaultValue={value} onInput={() => (typed.current = true)} {...props} />;
}
