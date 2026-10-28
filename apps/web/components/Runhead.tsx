import { Motif } from "./Motif";
import type { Plate } from "./plates";

/** The margin of a folio: the page's linocut plate, then the running head (the canto, then the sphere in red),
 * as the mocks set them. */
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
          head
        )}
      </div>
    </>
  );
}
