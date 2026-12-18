import type { CSSProperties } from "react";

import { geometry } from "./Mark";

/** The mark as a loader: the red point goes to the centre and each row of the triangle becomes a ring around it.
 * Every ring turns the same way and the innermost turns fastest. Three drawings by size: nine points on three rings,
 * five on two under 40 px, and under 24 px one ring drawn firmly with two points on it. `loop` opens once and keeps
 * orbiting (something is loading); `cycle` opens, turns and closes (a showpiece). The motion is in brand.css. */
const RINGS = {
  full: { radii: [11.2, 19.2, 27.2], dot: 3.3, core: 1.25, angles: [[180, 0], [210, 90, 330], [135, 225, 315, 45]] },
  small: { radii: [14.7, 26.1], dot: 4.7, core: 1.0, angles: [[180, 0], [210, 90, 330]] },
} as const;
const TINY = { radius: 23, dot: 5.6, core: 7.6 };

const px = (value: number) => `${value.toFixed(2)}px`;

export function Orbit({ size = 26, mode = "loop", label }: { size?: number; mode?: "loop" | "cycle"; label: string }) {
  if (size < 24) {
    return (
      <svg className="mk orbit loop tiny" viewBox="0 0 64 64" width={size} height={size} role="img" aria-label={label}>
        <circle className="track" cx="32" cy="32" r={TINY.radius} />
        <g className="ring k1">
          <circle cx={32 - TINY.radius} cy="32" r={TINY.dot} fill="currentColor" />
          <circle cx={32 + TINY.radius} cy="32" r={TINY.dot} fill="currentColor" />
        </g>
        <circle cx="32" cy="32" r={TINY.core} fill="var(--brand)" />
      </svg>
    );
  }
  const small = size < 40;
  const spec = small ? RINGS.small : RINGS.full;
  const { points, r } = geometry(small);
  const apex = points[0];
  const rows = spec.radii.map((_, i) => points.filter((p) => p.row === i + 1));
  const at = (p: { x: number; y: number }, ox: number, oy: number, k: number) =>
    ({ "--tx": px(p.x), "--ty": px(p.y), "--ox": px(ox), "--oy": px(oy), "--k": k.toFixed(3) }) as CSSProperties;
  return (
    <svg className={`mk orbit ${mode}${small ? " sm" : ""}`} viewBox="0 0 64 64" width={size} height={size} role="img" aria-label={label}>
      {spec.radii.map((radius) => (
        <circle key={radius} className="track" cx="32" cy="32" r={radius} />
      ))}
      {rows.map((row, i) => (
        <g key={i} className={`ring k${i + 1}`}>
          {row.map((p, j) => {
            const a = (spec.angles[i][j] * Math.PI) / 180;
            return <circle key={j} className="dot" r={r.toFixed(2)} fill="currentColor" style={at(p, 32 + spec.radii[i] * Math.cos(a), 32 + spec.radii[i] * Math.sin(a), spec.dot / r)} />;
          })}
        </g>
      ))}
      <circle className="dot core" r={r.toFixed(2)} fill="var(--brand)" style={at(apex, 32, 32, spec.core)} />
    </svg>
  );
}
