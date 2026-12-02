"use client";
// The live triangulation of the pitch: two phones play the truck anchors, the presenter's phone plays the tag.
// The dot is placed ONLY from the two ranges, with the same formula the truck uses.
import { Charm } from "next/font/google";
import { useEffect, useRef, useState, type ReactNode } from "react";
import SiteBar from "./SiteBar";
import { Dashes } from "./ui";

// The formula is written in a calligraphic hand, laid out as mathematics.
const script = Charm({ subsets: ["latin"], weight: ["400", "700"] });

type Range = { rA: number; rB: number };

declare global {
  interface Window {
    /** Where the phones' ranges plug in: push({ rA, rB }) in metres, release() to hand the tag back to the pointer. */
    __mayday_stage?: { push: (r: Range) => void; release: () => void };
  }
}

// Stage, in metres. Anchor B is the origin, anchor A is d along y, x is the distance from the anchor edge.
const DEPTH = 6;
const D = 5;
const START = { x: 3.2, y: 1.85 };

// Drawing: 100 units per metre, anchors on the right edge, B at the bottom.
const U = 100;
const PAD = { l: 60, t: 56, r: 50, b: 56 };
const VW = PAD.l + DEPTH * U + PAD.r;
const VH = PAD.t + D * U + PAD.b;
const X = (x: number) => PAD.l + (DEPTH - x) * U;
const Y = (y: number) => PAD.t + (D - y) * U;
const at = (x: number, y: number) => ({ left: `${(X(x) / VW) * 100}%`, top: `${(Y(y) / VH) * 100}%` });

const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
const f2 = (v: number) => v.toFixed(2);

/** The whole of the maths: two ranges and the anchor spacing in, a position out. */
function locate(rA: number, rB: number, d: number) {
  const y = (rB * rB - rA * rA + d * d) / (2 * d);
  const x = Math.sqrt(Math.max(0, rB * rB - y * y));
  return { x, y };
}

const Sq = () => <sup className="text-[0.55em]">2</sup>;
const Sub = ({ children }: { children: ReactNode }) => <sub className="text-[0.55em]">{children}</sub>;

function Frac({ top, bottom }: { top: ReactNode; bottom: ReactNode }) {
  return (
    <span className="inline-flex flex-col items-center">
      <span className="whitespace-nowrap px-2 pb-1">{top}</span>
      <span className="h-[1.6px] self-stretch bg-current" />
      <span className="whitespace-nowrap px-2 pt-1.5">{bottom}</span>
    </span>
  );
}

function Root({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-stretch">
      <svg width="20" viewBox="0 0 20 40" preserveAspectRatio="none" style={{ height: "auto" }} aria-hidden="true">
        <path d="M1 25 L5 22.5 L10 37.5 L19 1" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
      </svg>
      <span className="whitespace-nowrap border-t-[1.8px] border-current pb-1 pl-1 pr-2 pt-1.5">{children}</span>
    </span>
  );
}

function Line({ k, v }: { k: React.ReactNode; v: string }) {
  return (
    <div className="hud-line flex items-baseline justify-between py-2">
      <span className="mono text-[13px] text-ink2">{k}</span>
      <span className="num text-[26px] leading-none">
        {v}
        <span className="ml-1.5 text-[14px]">m</span>
      </span>
    </div>
  );
}

export default function Stage() {
  const [truth, setTruth] = useState(START); // where the pointer holds the tag
  const [feed, setFeed] = useState<Range | null>(null); // ranges from the phones, when they are on
  const wrap = useRef<HTMLDivElement>(null);
  const drag = useRef(false);

  useEffect(() => {
    const on = (e: Event) => {
      const r = (e as CustomEvent<Partial<Range> | null>).detail;
      if (r && Number.isFinite(r.rA) && Number.isFinite(r.rB)) setFeed({ rA: Math.max(0, r.rA!), rB: Math.max(0, r.rB!) });
    };
    window.addEventListener("mayday:range", on);
    window.__mayday_stage = {
      push: (r) => window.dispatchEvent(new CustomEvent("mayday:range", { detail: r })),
      release: () => setFeed(null),
    };
    return () => {
      window.removeEventListener("mayday:range", on);
      delete window.__mayday_stage;
    };
  }, []);

  // What the two anchors measure, then the position the formula gives back. The dot is drawn from `p` only.
  const rA = feed ? feed.rA : Math.hypot(truth.x, truth.y - D);
  const rB = feed ? feed.rB : Math.hypot(truth.x, truth.y);
  const p = locate(rA, rB, D);
  const px = clamp(p.x, 0, DEPTH);
  const py = clamp(p.y, 0, D);

  const move = (x: number, y: number) => {
    setFeed(null);
    setTruth({ x: clamp(x, 0, DEPTH), y: clamp(y, 0, D) });
  };
  const fromPointer = (cx: number, cy: number) => {
    const r = wrap.current?.getBoundingClientRect();
    if (!r) return;
    move(DEPTH - (((cx - r.left) / r.width) * VW - PAD.l) / U, D - (((cy - r.top) / r.height) * VH - PAD.t) / U);
  };
  const onKey = (e: React.KeyboardEvent) => {
    const s = e.shiftKey ? 0.25 : 0.05;
    const step: Record<string, [number, number]> = { ArrowLeft: [s, 0], ArrowRight: [-s, 0], ArrowUp: [0, s], ArrowDown: [0, -s] };
    const k = step[e.key];
    if (!k) return;
    e.preventDefault();
    move(p.x + k[0], p.y + k[1]);
  };

  return (
    <div className="min-h-screen bg-ground">
      <SiteBar />
      <main className="mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-5 pb-16 pt-10">
        <div className="flex flex-col gap-4 px-1 pb-4">
          <Dashes />
          <h1 className="display text-[44px] font-light leading-none sm:text-[60px]">Stage</h1>
        </div>

        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_400px]">
          <section className="card p-3 sm:p-5" aria-label="Stage plan">
            <div
              ref={wrap}
              className="relative mx-auto w-full cursor-crosshair select-none"
              style={{ aspectRatio: `${VW} / ${VH}`, maxWidth: `calc((100vh - 150px) * ${VW / VH})`, touchAction: "none" }}
              onPointerDown={(e) => {
                drag.current = true;
                e.currentTarget.setPointerCapture(e.pointerId);
                fromPointer(e.clientX, e.clientY);
              }}
              onPointerMove={(e) => {
                if (drag.current) fromPointer(e.clientX, e.clientY);
              }}
              onPointerUp={() => (drag.current = false)}
              onPointerCancel={() => (drag.current = false)}
            >
              <svg viewBox={`0 0 ${VW} ${VH}`} className="absolute inset-0 h-full w-full" aria-hidden="true">
                <defs>
                  <clipPath id="stage-clip">
                    <rect x={X(DEPTH)} y={Y(D)} width={DEPTH * U} height={D * U} />
                  </clipPath>
                  <radialGradient id="tag-halo">
                    <stop offset="0" stopColor="#ff8a1f" stopOpacity="0.55" />
                    <stop offset="0.45" stopColor="#ff8a1f" stopOpacity="0.16" />
                    <stop offset="1" stopColor="#ff8a1f" stopOpacity="0" />
                  </radialGradient>
                </defs>

                {/* one-metre grid */}
                <g stroke="rgba(255,255,255,0.07)" strokeWidth={1} vectorEffect="non-scaling-stroke">
                  {Array.from({ length: DEPTH - 1 }, (_, i) => (
                    <line key={`v${i}`} x1={X(i + 1)} x2={X(i + 1)} y1={Y(0)} y2={Y(D)} vectorEffect="non-scaling-stroke" />
                  ))}
                  {Array.from({ length: D - 1 }, (_, i) => (
                    <line key={`h${i}`} x1={X(0)} x2={X(DEPTH)} y1={Y(i + 1)} y2={Y(i + 1)} vectorEffect="non-scaling-stroke" />
                  ))}
                </g>

                {/* the two range circles and the two ranges */}
                <g clipPath="url(#stage-clip)" fill="none">
                  <circle cx={X(0)} cy={Y(D)} r={rA * U} stroke="rgba(255,255,255,0.55)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
                  <circle cx={X(0)} cy={Y(0)} r={rB * U} stroke="rgba(255,255,255,0.55)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
                </g>
                <g stroke="rgba(255,255,255,0.4)" strokeWidth={1} strokeDasharray="5 5">
                  <line x1={X(0)} y1={Y(D)} x2={X(px)} y2={Y(py)} vectorEffect="non-scaling-stroke" />
                  <line x1={X(0)} y1={Y(0)} x2={X(px)} y2={Y(py)} vectorEffect="non-scaling-stroke" />
                </g>

                {/* the stage */}
                <rect x={X(DEPTH)} y={Y(D)} width={DEPTH * U} height={D * U} fill="none" stroke="#fff" strokeWidth={1.25} vectorEffect="non-scaling-stroke" />

                {/* anchors: white squares */}
                <rect x={X(0) - 9} y={Y(D) - 9} width={18} height={18} fill="#fff" />
                <rect x={X(0) - 9} y={Y(0) - 9} width={18} height={18} fill="#fff" />

                {/* the tag, at the position the formula returned */}
                <circle cx={X(px)} cy={Y(py)} r={46} fill="url(#tag-halo)" />
                <circle cx={X(px)} cy={Y(py)} r={11} fill="#ff8a1f" />
              </svg>

              {/* labels, in real pixels so they stay readable on a phone */}
              <span className="pointer-events-none absolute -translate-x-1/2 -translate-y-full pb-2 text-[13px] text-ink2" style={at(DEPTH / 2, D)}>
                Back of stage
              </span>
              <span className="pointer-events-none absolute text-[13px] text-ink2" style={{ ...at(DEPTH, D / 2), transform: "translate(-50%, -50%) rotate(-90deg) translateY(-16px)" }}>
                Audience
              </span>
              <span className="pointer-events-none absolute -translate-y-full whitespace-nowrap pb-3.5 text-[13px] text-ink2" style={{ top: at(0, D).top, right: `${((PAD.r - 12) / VW) * 100}%` }}>
                <span className="display text-[15px] text-ink">A</span> · Truck rear
              </span>
              <span className="pointer-events-none absolute whitespace-nowrap pt-3.5 text-[13px] text-ink2" style={{ top: at(0, 0).top, right: `${((PAD.r - 12) / VW) * 100}%` }}>
                <span className="display text-[15px] text-ink">B</span> · Truck front
              </span>
              <span className="mono pointer-events-none absolute whitespace-nowrap text-[12.5px] text-ink2" style={{ ...at(0, D / 2), transform: "translate(-50%, -50%) rotate(90deg) translateY(-18px)" }}>
                d {f2(D)} m
              </span>
              <span className="mono pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-md bg-[#070708]/85 px-1.5 py-0.5 text-[12.5px]" style={at(px / 2, (py + D) / 2)}>
                r<sub>A</sub> {f2(rA)}
              </span>
              <span className="mono pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-md bg-[#070708]/85 px-1.5 py-0.5 text-[12.5px]" style={at(px / 2, py / 2)}>
                r<sub>B</sub> {f2(rB)}
              </span>

              <button
                type="button"
                className="absolute h-11 w-11 -translate-x-1/2 -translate-y-1/2 cursor-grab rounded-full outline-none focus-visible:ring-2 focus-visible:ring-white/70 active:cursor-grabbing"
                style={at(px, py)}
                aria-label={`Tag at x ${f2(p.x)} metres, y ${f2(p.y)} metres. Drag it, or move it with the arrow keys.`}
                onKeyDown={onKey}
              />
            </div>
          </section>

          <div className="flex flex-col gap-4">
            <section className="hud px-5 py-4" aria-label="Position readout">
              <div className="mono flex items-center justify-between gap-3 text-[12.5px] uppercase tracking-[0.06em] text-ink2">
                <span>Tag · ultra-wideband</span>
                <span className="flex items-center gap-2">
                  <span className={`h-1.5 w-1.5 rounded-full ${feed ? "bg-orange" : "bg-white/50"}`} style={feed ? { boxShadow: "0 0 10px rgba(255,138,31,0.8)" } : undefined} />
                  {feed ? "Phones" : "Pointer"}
                </span>
              </div>

              <div className="hud-line mt-3 grid grid-cols-2 gap-4 pb-3 pt-3">
                {(
                  [
                    ["x", p.x],
                    ["y", p.y],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k} className="flex flex-col gap-1">
                    <span className="mono text-[13px] text-ink2">{k}</span>
                    <span className="num whitespace-nowrap text-[46px] leading-none sm:text-[60px]">
                      {f2(v)}
                      <span className="ml-1.5 text-[20px]">m</span>
                    </span>
                  </div>
                ))}
              </div>

              <Line k="d" v={f2(D)} />
              <Line
                k={
                  <>
                    r<sub>A</sub>
                  </>
                }
                v={f2(rA)}
              />
              <Line
                k={
                  <>
                    r<sub>B</sub>
                  </>
                }
                v={f2(rB)}
              />

            </section>

            <section className={`${script.className} flex flex-col gap-7 px-2 py-3 text-[clamp(24px,2.2vw,32px)] leading-none`} aria-label="How the position is computed">
              <div className="flex flex-col gap-3" role="math" aria-label={`y equals r B squared minus r A squared plus d squared, over two d, equals ${f2(p.y)}`}>
                <div className="flex items-center gap-3">
                  <span>y =</span>
                  <Frac
                    top={
                      <>
                        r<Sub>B</Sub>
                        <Sq /> − r<Sub>A</Sub>
                        <Sq /> + d<Sq />
                      </>
                    }
                    bottom="2d"
                  />
                </div>
                <div className="flex items-center gap-3 pl-8">
                  <span>=</span>
                  <Frac
                    top={
                      <>
                        {f2(rB)}
                        <Sq /> − {f2(rA)}
                        <Sq /> + {f2(D)}
                        <Sq />
                      </>
                    }
                    bottom={<>2 · {f2(D)}</>}
                  />
                  <span className="whitespace-nowrap">
                    = <b className="font-bold">{f2(p.y)}</b>
                  </span>
                </div>
              </div>
              <div className="flex flex-col gap-3" role="math" aria-label={`x equals the square root of r B squared minus y squared, equals ${f2(p.x)}`}>
                <div className="flex items-center gap-3">
                  <span>x =</span>
                  <Root>
                    r<Sub>B</Sub>
                    <Sq /> − y<Sq />
                  </Root>
                </div>
                <div className="flex items-center gap-3 pl-8">
                  <span>=</span>
                  <Root>
                    {f2(rB)}
                    <Sq /> − {f2(p.y)}
                    <Sq />
                  </Root>
                  <span className="whitespace-nowrap">
                    = <b className="font-bold">{f2(p.x)}</b>
                  </span>
                </div>
              </div>
            </section>
            <p className="px-1 text-[14px] text-ink2">Ultra-wideband ranging, about 10 cm in the open.</p>
          </div>
        </div>
      </main>
    </div>
  );
}
