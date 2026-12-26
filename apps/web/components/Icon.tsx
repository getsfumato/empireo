/** The icon sprite, rendered once per page, and the inline <use> that points into it. One stroke weight, drawn on a
 * 24-unit grid; the set is the one in design/v2. */
const ICONS: Record<string, string> = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  right: '<path d="m9 6 6 6-6 6"/>',
  left: '<path d="m15 6-6 6 6 6"/>',
  history: '<path d="M3.5 12a8.5 8.5 0 1 0 2.6-6.1L3.5 8.5"/><path d="M3.5 3.5v5h5M12 7.5V12l3 2"/>',
  shield: '<path d="M12 3.5 19.5 6v6c0 4.6-3.2 7.6-7.5 8.500C7.700 19.600 4.500 16.600 4.500 12V6z"/>',
  tag: '<path d="M3.5 12.500v-9h9L21 12l-9 9z"/><circle cx="8" cy="8" r="1.300"/>',
  layers: '<path d="m12 3.500 9 4.700-9 4.700-9-4.700z"/><path d="m3 13 9 4.700 9-4.700"/>',
  book: '<path d="M5 4.500h13.500v15H6.500A1.500 1.500 0 0 1 5 18z"/><path d="M5 18a1.500 1.500 0 0 1 1.500-1.500h12"/>',
  grid: '<rect x="4" y="4" width="6.500" height="6.500" rx="1"/><rect x="13.500" y="4" width="6.500" height="6.500" rx="1"/><rect x="4" y="13.500" width="6.500" height="6.500" rx="1"/><rect x="13.500" y="13.500" width="6.500" height="6.500" rx="1"/>',
  merge: '<circle cx="6.500" cy="6" r="2.300"/><circle cx="6.500" cy="18" r="2.300"/><circle cx="17.500" cy="12" r="2.300"/><path d="M6.500 8.300v7.400M6.500 9c0 2.500 3 3 8.700 3"/>',
  sliders: '<path d="M4 7h9m5 0h2M4 12h3m5 0h8M4 17h11m5 0h0"/><circle cx="15.500" cy="7" r="2"/><circle cx="9.500" cy="12" r="2"/><circle cx="17.500" cy="17" r="2"/>',
  download: '<path d="M12 4v11m-4.500-4.500L12 15l4.500-4.500M5 19.500h14"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  lock: '<rect x="5" y="10.500" width="14" height="9.500" rx="2"/><path d="M8 10.500V8a4 4 0 0 1 8 0v2.500"/>',
  check: '<path d="m5 12.500 4.500 4.500L19 7.500"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  doc: '<path d="M7 3.500h7l4 4v13H7z"/><path d="M14 3.500v4h4M9.500 12.500h6M9.500 16h6"/>',
  key: '<circle cx="8" cy="15" r="3.500"/><path d="m10.500 12.500 8-8m-3 3 2.500 2.500"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>',
  warn: '<path d="M12 4 2.500 20h19L12 4Z"/><path d="M12 10v4.500M12 17.500v.5"/>',
  branch: '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="9" r="2"/><path d="M6 7v10M18 11c0 4-12 2-12 6"/>',
  github: '<path d="M9 19c-4 1.300-4-2-5.500-2.500M15 21v-3.500c0-1 .1-1.400-.5-2 2.800-.3 5.500-1.400 5.500-6a4.600 4.600 0 0 0-1.300-3.200 4.200 4.200 0 0 0-.1-3.200s-1.100-.3-3.500 1.300a12 12 0 0 0-6.200 0C6.500 2.800 5.400 3.100 5.400 3.100a4.200 4.200 0 0 0-.1 3.200A4.600 4.600 0 0 0 4 9.500c0 4.600 2.700 5.700 5.500 6-.6.6-.6 1.200-.5 2V21"/>',
  user: '<circle cx="12" cy="8.500" r="4"/><path d="M4.500 20c.8-3.800 3.700-6 7.500-6s6.700 2.200 7.500 6"/>',
  out: '<path d="M10 4.500H6A1.500 1.500 0 0 0 4.500 6v12A1.500 1.500 0 0 0 6 19.500h4M15 8l4 4-4 4M19 12H9.500"/>',
  card: '<rect x="3.500" y="5.500" width="17" height="13" rx="2"/><path d="M3.500 10h17M7 14.500h4"/>',
  sync: '<path d="M20 12a8 8 0 0 1-14.500 4.600M4 12a8 8 0 0 1 14.500-4.600"/><path d="M18 3v4.500h-4.500M6 21v-4.500h4.500"/>',
};

export type IconName = keyof typeof ICONS;

export function IconSprite() {
  return (
    <svg aria-hidden="true" style={{ position: "absolute", width: 0, height: 0, overflow: "hidden" }}>
      {Object.entries(ICONS).map(([name, body]) => (
        <symbol key={name} id={`i-${name}`} viewBox="0 0 24 24" dangerouslySetInnerHTML={{ __html: body }} />
      ))}
    </svg>
  );
}

/** `chev` is the older name of `right`; the pages written before the forge layout still ask for it. */
export function Icon({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg className="ic" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <use href={`#i-${name === "chev" ? "right" : name}`} />
    </svg>
  );
}
