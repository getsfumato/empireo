import { getTranslations } from "next-intl/server";

import { PlateMark } from "./PlateMark";
import type { Plate } from "./plates";

/** One linocut plate in the folio margin. The markup is our own static SVG (components/plates.ts), never user input. */
export async function Motif({ plate }: { plate: Plate }) {
  const t = await getTranslations("Motif");
  return <PlateMark plate={plate} label={t(plate)} />;
}
