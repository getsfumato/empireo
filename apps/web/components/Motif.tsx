import { getTranslations } from "next-intl/server";

import { PLATES, type Plate } from "./plates";

/** One linocut plate in the folio margin. The markup is our own static SVG (components/plates.ts), never user input. */
export async function Motif({ plate }: { plate: Plate }) {
  const t = await getTranslations("Motif");
  return (
    <div className="motif-wrap">
      <svg className="motif" viewBox="0 0 160 160" role="img" aria-label={t(plate)} xmlns="http://www.w3.org/2000/svg" dangerouslySetInnerHTML={{ __html: PLATES[plate] }} />
    </div>
  );
}
