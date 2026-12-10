import { Motif } from "./Motif";
import type { Plate } from "./plates";

/** The margin of a folio: one linocut, then a running head that is only a name. */
export function Runhead({ head, plate }: { head: string; plate?: Plate }) {
  return (
    <>
      {plate ? <Motif plate={plate} /> : null}
      <div className="runhead">
        <b>{head}</b>
      </div>
    </>
  );
}
