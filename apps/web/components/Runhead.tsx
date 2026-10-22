/** The running head of a folio: the canto, then the sphere in red, as the mocks set them. */
export function Runhead({ head }: { head: string }) {
  const parts = head.split(" · ");
  const last = parts[parts.length - 1];
  return (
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
  );
}
