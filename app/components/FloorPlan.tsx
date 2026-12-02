"use client";
// One floor from above, drawn from the same IFC package as the 3D view.
import { building, centroid, flatAnchor, levelBox, type Pt } from "@/lib/building";
import type { Incident } from "@/lib/events";

const d = (poly: Pt[]) => `M${poly.map((p) => p.join(",")).join("L")}Z`;

interface Props {
  level: number;
  incident: Incident;
  /** draw only this flat lit, the rest quiet */
  focusFlat?: string;
  className?: string;
  labels?: boolean;
}

export default function FloorPlan({ level, incident, focusFlat, className, labels = true }: Props) {
  const b = levelBox(level);
  const pad = 46;
  const vb = `${b.x0 - pad} ${b.y0 - pad} ${b.x1 - b.x0 + pad * 2} ${b.y1 - b.y0 + pad * 2}`;
  const lv = building.levels.find((l) => l.level === level)!;
  const rooms = building.rooms.filter((r) => r.level === level);
  const stair = building.stairs.flatMap((s) => s.zones.filter((z) => z.level === level).map((z) => ({ id: s.id, zone: z.zone })));
  const flats = incident.flats.filter((f) => f.level === level);
  const crews = incident.crews.filter((c) => c.level === level);
  const route = incident.route?.paths.find((p) => p.level === level);
  const hazards = incident.hazards.filter((h) => h.level === level);

  const fillOf = (flat: string) => {
    const f = flats.find((x) => x.id === flat);
    if (focusFlat) return flat === focusFlat ? "rgba(255,138,31,0.9)" : "rgba(255,255,255,0.03)";
    if (!f) return "none";
    if (f.status === "inside") return "rgba(255,138,31,0.9)";
    if (f.status === "calling") return "rgba(255,138,31,0.14)";
    if (f.status === "no_answer") return "rgba(255,255,255,0.16)";
    if (f.status === "unknown") return "none";
    return "rgba(255,255,255,0.05)";
  };

  return (
    <svg viewBox={vb} className={className} role="img" aria-label={`Plan of floor ${level}`}>
      <defs>
        <filter id="fp-glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="9" />
        </filter>
        <filter id="fp-soft" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="4" />
        </filter>
      </defs>
      {lv.outline.map((o, i) => (
        <path key={i} d={d(o.outer) + o.holes.map(d).join("")} fill="rgba(255,255,255,0.025)" stroke="rgba(255,255,255,0.5)" strokeWidth="1.6" fillRule="evenodd" />
      ))}
      {rooms.map((r) => (
        <path
          key={r.id}
          d={d(r.zone)}
          fill={r.flat ? fillOf(r.flat) : "none"}
          fillOpacity={r.outdoor ? 0.45 : 1}
          stroke={r.outdoor ? "rgba(255,255,255,0.1)" : "rgba(255,255,255,0.2)"}
          strokeWidth="1.2"
        />
      ))}
      {stair.map((s) => (
        <g key={s.id}>
          <path d={d(s.zone)} fill="none" stroke="rgba(255,255,255,0.8)" strokeWidth="1.8" />
          {labels ? (
            <text x={centroid(s.zone)[0]} y={centroid(s.zone)[1] + 6} textAnchor="middle" fontSize="17" fill="rgba(255,255,255,0.8)" style={{ fontFamily: "var(--font-mono)" }}>
              {s.id}
            </text>
          ) : null}
        </g>
      ))}
      {labels
        ? flats.map((f) => {
            const a = flatAnchor(f.id);
            if (!a) return null;
            const lit = focusFlat ? f.id === focusFlat : f.status === "inside";
            return (
              <text key={f.id} x={a.x} y={a.y + 7} textAnchor="middle" fontSize="20" fill={lit ? "#120900" : "rgba(255,255,255,0.6)"} fontWeight={lit ? 500 : 400} style={{ fontFamily: "var(--font-mono)" }}>
                {f.id}
              </text>
            );
          })
        : null}
      {route ? (
        <g fill="none" strokeLinecap="round" strokeLinejoin="round">
          <polyline points={route.points.map((p) => p.join(",")).join(" ")} stroke="#2ee6c5" strokeWidth="14" opacity="0.55" filter="url(#fp-glow)" />
          <polyline points={route.points.map((p) => p.join(",")).join(" ")} stroke="#2ee6c5" strokeWidth="5" />
        </g>
      ) : null}
      {hazards.map((h) => (
        <g key={h.id} transform={`translate(${h.x},${h.y})`} fill="none" stroke="#fff" strokeWidth="2.4" strokeLinejoin="round">
          <path d="M0,-16 15,11 -15,11Z" fill="#050506" />
          <path d="M0,-6V3" strokeLinecap="round" />
        </g>
      ))}
      {crews.map((c) => {
        const col = c.mayday ? "#ff2d2d" : "#ff8a1f";
        return (
          <g key={c.unit} transform={`translate(${c.x},${c.y})`}>
            <circle r={c.mayday ? 34 : 20} fill={col} opacity="0.5" filter="url(#fp-glow)" />
            {c.mayday ? (
              <>
                <circle r="16" fill="none" stroke={col} strokeWidth="2" className="ping" style={{ transformBox: "fill-box", transformOrigin: "center" }} />
                <circle r="16" fill="none" stroke={col} strokeWidth="2" className="ping" style={{ transformBox: "fill-box", transformOrigin: "center", animationDelay: "0.8s" }} />
              </>
            ) : null}
            <circle r="9" fill={col} stroke="#050506" strokeWidth="2.5" />
          </g>
        );
      })}
    </svg>
  );
}
