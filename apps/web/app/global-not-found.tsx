import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";

import { BarePage } from "@/components/BarePage";

import "./globals.css";

// An address that no route matches at all (deeper than any brain page, say). It skips the locale layout, so it loads
// the styles and fonts itself and speaks both languages.
const sans = Geist({ subsets: ["latin"], variable: "--font-geist", display: "swap" });
const mono = Geist_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-geist-mono", display: "swap" });

export const metadata: Metadata = { title: "Not found · Empireo" };

export default function GlobalNotFound() {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="ui">
        <BarePage
          state="lost"
          en={{ title: "This page is not here", body: "That address does not match a project or a brain." }}
          es={{ title: "Esta página no está", body: "Esa dirección no corresponde a un proyecto ni a un brain." }}
        />
      </body>
    </html>
  );
}
