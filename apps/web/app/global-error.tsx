"use client";

import { useEffect } from "react";

import { BarePage } from "@/components/BarePage";

import "./globals.css";

/** A failure in the locale layout itself, which no other error boundary covers. It replaces the whole document, so
 * it brings its own html and body and speaks both languages. No stack and no digest. */
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <html lang="en">
      <body className="ui">
        <BarePage
          state="off"
          en={{ title: "This page could not be read", body: "Empireo could not finish reading this page. Nothing was changed. Try again in a moment." }}
          es={{ title: "No se pudo leer esta página", body: "Empireo no pudo terminar de leer esta página. No se cambió nada. Probá de nuevo en un momento." }}
          action={
            <button className="btn" type="button" onClick={() => retry()}>
              Try again · Reintentar
            </button>
          }
        />
      </body>
    </html>
  );
}
