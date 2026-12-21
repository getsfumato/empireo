"use client";

import { Geist, Geist_Mono } from "next/font/google";
import { useEffect } from "react";

import { BarePage } from "@/components/BarePage";

import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-geist", display: "swap" });
const mono = Geist_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-geist-mono", display: "swap" });

/** A failure in the locale layout itself, which no other error boundary covers. It replaces the whole document, so
 * it brings its own html and body and speaks both languages. No stack and no digest. */
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="ui">
        <title>Something went wrong · Empireo</title>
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
