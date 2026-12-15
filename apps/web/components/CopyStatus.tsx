"use client";

import { useEffect, useState } from "react";

/** One live region for the whole page. Each Digest used to carry its own, which is a few hundred on a history page. */
let announce: (message: string) => void = () => {};

export function announceCopy(message: string) {
  announce(message);
}

export function CopyStatus() {
  const [message, setMessage] = useState("");
  useEffect(() => {
    announce = (next) => {
      setMessage("");
      queueMicrotask(() => setMessage(next));
    };
    return () => {
      announce = () => {};
    };
  }, []);
  return (
    <div className="copy-status" aria-live="polite" role="status">
      {message}
    </div>
  );
}
