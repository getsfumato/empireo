import { PLATES, type Plate } from "./plates";

/** The linocut itself, with no translation lookup, so a client page can place one plate. */
export function PlateMark({ plate, label }: { plate: Plate; label: string }) {
  return (
    <div className="motif-wrap">
      <svg className="motif" viewBox="0 0 160 160" role="img" aria-label={label} xmlns="http://www.w3.org/2000/svg" dangerouslySetInnerHTML={{ __html: PLATES[plate] }} />
    </div>
  );
}
