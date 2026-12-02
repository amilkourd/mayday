import type { ReactNode, SVGProps } from "react";

type P = SVGProps<SVGSVGElement> & { size?: number };
function Svg({ size = 20, children, ...p }: P & { children: ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...p}
    >
      {children}
    </svg>
  );
}

export const Icon = {
  search: (p: P) => (
    <Svg {...p}>
      <circle cx="11" cy="11" r="7" />
      <path d="m16.5 16.5 4.5 4.5" />
    </Svg>
  ),
  signal: (p: P) => (
    <Svg {...p}>
      <path d="M2.5 9.5a14 14 0 0 1 19 0M5.8 13a9.2 9.2 0 0 1 12.4 0M9 16.4a4.5 4.5 0 0 1 6 0" />
      <circle cx="12" cy="19.5" r="0.6" fill="currentColor" />
    </Svg>
  ),
  headset: (p: P) => (
    <Svg {...p}>
      <path d="M4 14v-2a8 8 0 0 1 16 0v2" />
      <rect x="2.5" y="13" width="4" height="6" rx="2" />
      <rect x="17.5" y="13" width="4" height="6" rx="2" />
      <path d="M19.5 19c0 1.7-1.6 2.5-4 2.5H13" />
    </Svg>
  ),
  bell: (p: P) => (
    <Svg {...p}>
      <path d="M6 16v-5a6 6 0 0 1 12 0v5l1.8 2H4.2L6 16zM10 21a2 2 0 0 0 4 0" />
      <path d="M3.5 6.5 5 5M20.5 6.5 19 5" />
    </Svg>
  ),
  up: (p: P) => (
    <Svg {...p}>
      <path d="m6 15 6-6 6 6" />
    </Svg>
  ),
  down: (p: P) => (
    <Svg {...p}>
      <path d="m6 9 6 6 6-6" />
    </Svg>
  ),
  check: (p: P) => (
    <Svg {...p}>
      <path d="m4.5 12.5 5 5 10-11" />
    </Svg>
  ),
  x: (p: P) => (
    <Svg {...p}>
      <path d="M6 6l12 12M18 6 6 18" />
    </Svg>
  ),
  play: (p: P) => (
    <Svg {...p} fill="currentColor" stroke="none">
      <path d="M7.5 4.5v15l12-7.5z" />
    </Svg>
  ),
  pause: (p: P) => (
    <Svg {...p} fill="currentColor" stroke="none">
      <rect x="6" y="4.5" width="4" height="15" rx="1" />
      <rect x="14" y="4.5" width="4" height="15" rx="1" />
    </Svg>
  ),
  restart: (p: P) => (
    <Svg {...p}>
      <path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v4.5h4.5" />
    </Svg>
  ),
  phone: (p: P) => (
    <Svg {...p}>
      <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z" />
    </Svg>
  ),
  sparkle: (p: P) => (
    <Svg {...p}>
      <path d="M10 4.5 11.6 9 16 10.5 11.6 12 10 16.5 8.4 12 4 10.5 8.4 9zM18 14.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z" />
    </Svg>
  ),
  clock: (p: P) => (
    <Svg {...p}>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 7.5V12l3 2" />
    </Svg>
  ),
  flats: (p: P) => (
    <Svg {...p}>
      <rect x="4.5" y="3.5" width="15" height="17" rx="2" />
      <path d="M9 8h1.5M13.5 8H15M9 12h1.5M13.5 12H15M10.5 20.5v-4h3v4" />
    </Svg>
  ),
  crew: (p: P) => (
    <Svg {...p}>
      <circle cx="9" cy="8.5" r="3" />
      <path d="M3.5 19.5a5.5 5.5 0 0 1 11 0M16 6a3 3 0 0 1 0 5.6M17.5 14.6a5.5 5.5 0 0 1 3 4.9" />
    </Svg>
  ),
  warn: (p: P) => (
    <Svg {...p}>
      <path d="M12 3.5 21.5 20h-19zM12 10v4.5" />
      <circle cx="12" cy="17.2" r="0.5" fill="currentColor" />
    </Svg>
  ),
  radio: (p: P) => (
    <Svg {...p}>
      <rect x="7" y="8" width="10" height="13" rx="2" />
      <path d="M10 8V3M10 12.5h4M10 16.5h4" />
    </Svg>
  ),
  turnLeft: (p: P) => (
    <Svg {...p} strokeWidth={2.4}>
      <path d="M18 20v-7a4 4 0 0 0-4-4H6M10 5 6 9l4 4" />
    </Svg>
  ),
  turnRight: (p: P) => (
    <Svg {...p} strokeWidth={2.4}>
      <path d="M6 20v-7a4 4 0 0 1 4-4h8M14 5l4 4-4 4" />
    </Svg>
  ),
  ear: (p: P) => (
    <Svg {...p}>
      <path d="M4 10v4M8 6.5v11M12 3.5v17M16 7.5v9M20 10.5v3" />
    </Svg>
  ),
  arrowRight: (p: P) => (
    <Svg {...p}>
      <path d="M4 12h15M13.5 6.5 19 12l-5.500 5.5" />
    </Svg>
  ),
  doc: (p: P) => (
    <Svg {...p}>
      <path d="M7 3.5h7l4 4V20a.5.5 0 0 1-.5.5h-10A.5.5 0 0 1 7 20zM14 3.500V8h4M10 12.500h5M10 16h5" />
    </Svg>
  ),
};

export function Exercise() {
  return <span className="exercise">EXERCISE</span>;
}

export function Badge({ n, tone = "orange" }: { n: number | string; tone?: "orange" | "red" }) {
  return <span className={`badge ${tone === "red" ? "badge-red" : "badge-orange"}`}>{n}</span>;
}

/** Three dashes above a card title, one lit: the pager of the quests reference. */
export function Dashes({ on = 0, n = 3 }: { on?: number; n?: number }) {
  return (
    <div className="flex items-center gap-1.5" aria-hidden="true">
      {Array.from({ length: n }, (_, i) => (
        <span key={i} className="h-[2px] rounded-full" style={{ width: i === on ? 24 : 8, background: i === on ? "#fff" : "rgba(255,255,255,0.28)" }} />
      ))}
    </div>
  );
}

/** A group heading inside a glass panel: icon, name, count in grey. */
export function Group({ icon, title, count, children }: { icon: ReactNode; title: string; count?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="display flex items-center gap-2.5 px-1 text-[19px] font-light">
        <span className="text-ink2">{icon}</span>
        {title}
        {count ? <span className="text-ink2">({count})</span> : null}
      </h3>
      {children}
    </section>
  );
}
