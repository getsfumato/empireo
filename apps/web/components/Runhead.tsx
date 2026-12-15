"use client";

import { useTranslations } from "next-intl";

import { PlateMark } from "./PlateMark";
import type { Plate } from "./plates";

/** The margin of a folio: one linocut, then a running head that is only a name.
 * Client-safe, so the brain error page can use the same margin as every other folio. */
export function Runhead({ head, plate }: { head: string; plate?: Plate }) {
  const t = useTranslations("Motif");
  return (
    <>
      {plate ? <PlateMark plate={plate} label={t(plate)} /> : null}
      <div className="runhead">
        <b>{head}</b>
      </div>
    </>
  );
}
