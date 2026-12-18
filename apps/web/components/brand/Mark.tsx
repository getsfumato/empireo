/** The mark: ten points in a triangle, nine paper and one vermilion at the apex. Under 24 px it is drawn with six
 * larger points, because ten of them close up. Geometry is the one in design/v2/brand.py, for a 64-unit square. */
const SIN60 = Math.sin(Math.PI / 3);
const BOX = 64;

export type Point = { x: number; y: number; row: number };

export function geometry(small: boolean): { points: Point[]; r: number } {
  const rows = small ? 3 : 4;
  const s = (BOX * (small ? 21 : 15)) / 64;
  const top = BOX / 2 - ((rows - 1) * s * SIN60) / 2 - 0.07 * s;
  const points: Point[] = [];
  for (let row = 0; row < rows; row++) {
    for (let j = 0; j <= row; j++) points.push({ x: BOX / 2 + (j - row / 2) * s, y: top + row * s * SIN60, row });
  }
  return { points, r: (small ? 0.38 : 0.34) * s };
}

const n = (value: number) => value.toFixed(2);

export function Mark({ size = 30, small = size < 24, label, className = "mk" }: { size?: number; small?: boolean; label?: string; className?: string }) {
  const { points, r } = geometry(small);
  return (
    <svg className={className} viewBox="0 0 64 64" width={size} height={size} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {points.map((p, i) => (
        <circle key={i} cx={n(p.x)} cy={n(p.y)} r={n(r)} fill={p.row === 0 ? "var(--brand)" : "currentColor"} />
      ))}
    </svg>
  );
}

/** Mark and wordmark. The wordmark is live text in the display face; `size` is the mark's side in pixels. */
export function Lockup({ size, className = "" }: { size?: number; className?: string }) {
  return (
    <span className={`lockup-d ${className}`.trim()} style={size ? ({ "--mk": `${size}px` } as React.CSSProperties) : undefined}>
      <Mark size={size ?? 30} small={false} />
      <span className="wm">Empireo</span>
    </span>
  );
}
