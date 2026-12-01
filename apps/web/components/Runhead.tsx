import { Motif } from "./Motif";
import type { Plate } from "./plates";

/** The margin of a folio: one linocut, then the running head. A lone name is the sphere, in red.
 * Older heads still pass "cantica · number · SPHERE"; only the last part is the sphere. */
export function Runhead({ head, plate }: { head: string; plate?: Plate }) {
  const parts = head.split(" · ");
  const last = parts[parts.length - 1];
  return (
    <>
      {plate ? <Motif plate={plate} /> : null}
      <div className="runhead">
        {parts.length > 1 ? (
          <>
            <span>{parts.slice(0, -1).join(" · ")}</span>
            <br />
            <b>{last}</b>
          </>
        ) : (
          <b>{head}</b>
        )}
      </div>
    </>
  );
}
