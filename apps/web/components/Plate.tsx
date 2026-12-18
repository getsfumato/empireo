"use client";

import { useEffect, useRef, useState } from "react";

import { startShade } from "./plate-shade";

/** Doré's rose (Gustave Doré, 1868) as a part: a still outer field, four bands that turn slowly, the light at the
 * centre, and the two figures in red. It is decoration, hidden from assistive technology: the words beside it carry
 * the meaning. `state` says what the page has to tell: nothing published yet (`void`, the rose as a dashed
 * layout), an address that leads nowhere (`lost`, the rose without its centre), a read that failed (`off`, the plate
 * printed out of register). The bands only turn while the plate is on screen.
 *
 * With `shade`, a fragment shader draws the same picture where WebGL is available, and adds what the masked layers
 * cannot: a lamp that follows the pointer, a slow wave of light from the centre, and sparks. The layers stay as the
 * fallback. */
export function Plate({ state = "", shade = false, className = "" }: { state?: "" | "void" | "lost" | "off"; shade?: boolean; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [live, setLive] = useState(false);
  const [lit, setLit] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const observer = new IntersectionObserver(([entry]) => setLive(entry.isIntersecting), { rootMargin: "80px" });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const el = ref.current;
    if (!shade || !el) return;
    const control = new AbortController();
    let stop: (() => void) | undefined;
    startShade(el, control.signal)
      .then((end) => {
        stop = end ?? undefined;
        if (end) setLit(true);
      })
      .catch(() => undefined);
    return () => {
      control.abort();
      stop?.();
      setLit(false);
    };
  }, [shade]);
  return (
    <div ref={ref} className={["plate", state, live ? "live" : "", lit ? "gl-on" : "", className].filter(Boolean).join(" ")} aria-hidden="true">
      <i className="out" />
      <i className="rd" />
      <i className="rc" />
      <i className="rb" />
      <i className="ra" />
      <i className="core" />
      <i className="pair" />
    </div>
  );
}
