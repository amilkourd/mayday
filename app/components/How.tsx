"use client";
// How Mayday works: what runs in the truck, what the cloud adds when there is signal. One fixed canvas of nodes
// over an SVG of lines; it scales down a little, then scrolls sideways.
import { useEffect, useRef, useState } from "react";
import SiteBar from "./SiteBar";
import { Dashes, Icon } from "./ui";

const W = 1344;
const H = 776;
const MIN_SCALE = 0.9; // below this the 14px lines would drop under 12.5px: scroll instead

type Tone = "plain" | "seraph" | "command";
type Node = { id: string; x: number; y: number; w: number; h: number; title: string; lines?: string[]; tone?: Tone };

// ---------- cloud band ----------
const CY = 60;
const CH = 112;
const CLOUD: Node[] = [
  { id: "factory", x: 24, y: CY, w: 240, h: CH, title: "Nebius Token Factory", lines: ["Super VL writes training data, reads plan photos"] },
  { id: "training", x: 288, y: CY, w: 240, h: CH, title: "Training · B200 and H200", lines: ["NVIDIA Nemotron becomes", "Seraph Flash + Seraph 120B"] },
  { id: "tavily", x: 552, y: CY, w: 240, h: CH, title: "Tavily", lines: ["Hazard lookup, official sources only"] },
  { id: "supabase", x: 816, y: CY, w: 240, h: CH, title: "Supabase", lines: ["Incident record, next training data"] },
  { id: "vercel", x: 1080, y: CY, w: 240, h: CH, title: "Vercel", lines: ["Live link + Fireground Bench"] },
];

// ---------- truck band ----------
const R1 = 336; // tags row
const R2 = 484; // radio row
const RH = 108;
const TRUCK: Node[] = [
  { id: "tags", x: 24, y: R1, w: 210, h: RH, title: "Tags + 2 truck anchors", lines: ["Barometer · ranging radio"] },
  { id: "radio", x: 24, y: R2, w: 210, h: RH, title: "Radio + residents' calls" },
  { id: "positions", x: 262, y: R1, w: 200, h: RH, title: "Positions", lines: ["Code: triangulation + floor"] },
  { id: "stt", x: 262, y: R2, w: 200, h: RH, title: "Speech-to-text", lines: ["NVIDIA Parakeet"] },
  { id: "flash", x: 490, y: R2, w: 196, h: RH, title: "Seraph Flash", lines: ["Calls + every radio message"], tone: "seraph" },
  { id: "big", x: 714, y: R1, w: 216, h: R2 + RH - R1, title: "Seraph 120B", lines: ["Keeps the roster", "Mayday · LUNAR", "Proposes orders"], tone: "seraph" },
  { id: "command", x: 958, y: 402, w: 164, h: 124, title: "Command tablet", lines: ["Confirm or reject every order"], tone: "command" },
  { id: "out", x: 1150, y: 402, w: 170, h: 124, title: "Radio + calls out", lines: ["Only what Command confirmed"] },
  { id: "log", x: 478, y: 656, w: 220, h: 96, title: "Incident log", lines: ["Postgres, append-only"] },
  { id: "library", x: 722, y: 656, w: 250, h: 96, title: "Building library", lines: ["One package per building, from the IFC"] },
];

// ---------- lines ----------
type Pt = [number, number];
/** A path through right-angle waypoints, corners rounded. */
function route(pts: Pt[], r = 14) {
  let d = `M${pts[0][0]} ${pts[0][1]}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const [px, py] = pts[i - 1];
    const [cx, cy] = pts[i];
    const [nx, ny] = pts[i + 1];
    const d1 = Math.hypot(cx - px, cy - py);
    const d2 = Math.hypot(nx - cx, ny - cy);
    const rr = Math.min(r, d1 / 2, d2 / 2);
    const ax = Math.round(cx - ((cx - px) / d1) * rr);
    const ay = Math.round(cy - ((cy - py) / d1) * rr);
    const bx = Math.round(cx + ((nx - cx) / d2) * rr);
    const by = Math.round(cy + ((ny - cy) / d2) * rr);
    d += ` L${ax} ${ay} Q${cx} ${cy} ${bx} ${by}`;
  }
  const last = pts[pts.length - 1];
  return `${d} L${last[0]} ${last[1]}`;
}

const mid1 = R1 + RH / 2; // 390
const mid2 = R2 + RH / 2; // 538
const midBig = (R1 + R2 + RH) / 2; // 464
const WEIGHTS_Y = 228;
const STORE_Y = 624;

// [waypoints, arrow at the end]
const LINES: [Pt[], boolean][] = [
  // cloud
  [[[264, CY + CH / 2], [288, CY + CH / 2]], true],
  // trained weights: training, down into the truck, into both Seraph models
  [[[408, CY + CH], [408, WEIGHTS_Y], [822, WEIGHTS_Y], [822, R1]], true],
  [[[588, WEIGHTS_Y], [588, R2]], true],
  // truck, left to right
  [[[234, mid1], [262, mid1]], true],
  [[[234, mid2], [262, mid2]], true],
  [[[462, mid1], [714, mid1]], true],
  [[[462, mid2], [490, mid2]], true],
  [[[686, mid2], [714, mid2]], true],
  [[[930, midBig], [958, midBig]], true],
  [[[1122, midBig], [1150, midBig]], true],
  // the log and the library feed both models
  [[[588, 656], [588, R2 + RH]], true],
  [[[847, 656], [847, R2 + RH]], true],
  [[[588, STORE_Y], [847, STORE_Y]], false],
];

// Where each Seraph model comes from: an open NVIDIA model, trained by us.
const MODELS = [
  {
    base: "Nemotron 3.5 Lightning",
    size: "30B parameters, 3B active per token",
    how: "LoRA adapter",
    name: "Seraph Flash",
    job: "Every phone call with a resident and every radio message",
  },
  {
    base: "Nemotron 3.5 Super VL",
    size: "120B parameters, 12B active per token",
    how: "LoRA adapter",
    name: "Seraph 120B",
    job: "The roster, the Mayday report, conflicts and proposed orders",
  },
];

function Box({ n }: { n: Node }) {
  const tone = n.tone ?? "plain";
  const cls = tone === "seraph" ? "tint-orange !rounded-[20px]" : tone === "command" ? "card !rounded-[20px] !border-white" : "card !rounded-[20px]";
  return (
    <div className={`${cls} absolute flex flex-col justify-center gap-1.5 px-4 py-3`} style={{ left: n.x, top: n.y, width: n.w, height: n.h }}>
      <span className="display flex items-center gap-2.5 text-[16px] leading-tight">
        {tone === "seraph" ? <span className="dot" /> : null}
        {n.title}
      </span>
      {n.lines?.map((l) => (
        <span key={l} className={`text-[14px] leading-snug text-ink2 ${tone === "seraph" ? "pl-[20px]" : ""}`}>
          {l}
        </span>
      ))}
    </div>
  );
}

export default function How() {
  const frame = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const el = frame.current;
    if (!el) return;
    // the observer also fires once when it starts watching
    const ro = new ResizeObserver(() => setScale(Math.min(1, Math.max(MIN_SCALE, el.clientWidth / W))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div className="min-h-screen bg-ground">
      <SiteBar />
      <main className="mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-5 pb-16 pt-10">
        <div className="flex flex-col gap-4 px-1 pb-4">
          <Dashes />
          <h1 className="display text-[44px] font-light leading-none sm:text-[60px]">How Mayday works</h1>
          <p className="display text-[20px] font-light text-ink2 sm:text-[24px]">Trained in the cloud. Runs in the truck.</p>
        </div>

        <div ref={frame} className="overflow-x-auto pb-2" tabIndex={0} role="group" aria-label="Infrastructure diagram. Scroll sideways to see all of it.">
          <div className="mx-auto" style={{ width: W * scale, height: H * scale }}>
            <div className="relative" style={{ width: W, height: H, transform: `scale(${scale})`, transformOrigin: "0 0" }}>
              {/* the two bands */}
              <section aria-label="Cloud, when there's signal" className="absolute left-0 top-0 rounded-[28px] border border-dashed border-white/20" style={{ width: W, height: 196 }}>
                <h2 className="display absolute left-6 top-[18px] text-[17px]">
                  Cloud <span className="text-ink2">· when there&apos;s signal</span>
                </h2>
              </section>
              <section aria-label="In the truck, no network needed" className="absolute left-0 rounded-[28px] border border-white/[0.14] bg-white/[0.025]" style={{ top: 260, width: W, height: H - 260 }}>
                <h2 className="display absolute left-6 top-[22px] max-w-[540px] text-[17px]">
                  In the truck <span className="text-ink2">· NVIDIA IGX Thor + RTX PRO 6000 · no network needed</span>
                </h2>
              </section>

              <svg className="pointer-events-none absolute inset-0" width={W} height={H} viewBox={`0 0 ${W} ${H}`} fill="none" aria-hidden="true">
                <defs>
                  <marker id="how-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">
                    <path d="M1 1 7 4 1 7" stroke="rgba(255,255,255,0.55)" strokeWidth="1.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
                  </marker>
                </defs>
                {LINES.map(([pts, arrow], i) => (
                  <path key={i} d={route(pts)} stroke="rgba(255,255,255,0.28)" strokeWidth={1.25} markerEnd={arrow ? "url(#how-arrow)" : undefined} />
                ))}
              </svg>

              <span className="mono absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-full border border-white/[0.14] bg-[#050506] px-3 py-1.5 text-[14px] leading-none text-ink" style={{ left: 498, top: WEIGHTS_Y }}>
                trained weights
              </span>

              {CLOUD.map((n) => (
                <Box key={n.id} n={n} />
              ))}
              {TRUCK.map((n) => (
                <Box key={n.id} n={n} />
              ))}
            </div>
          </div>
        </div>

        <section className="mt-10 flex flex-col gap-6 px-1" aria-labelledby="seraph-title">
          <div className="flex flex-col gap-4">
            <Dashes on={1} />
            <h2 id="seraph-title" className="display text-[32px] font-light leading-tight sm:text-[40px]">
              Seraph is built from NVIDIA models
            </h2>
            <p className="max-w-[780px] text-[17px] leading-relaxed text-ink2">
              Seraph is Mayday&apos;s own family of models. Each one starts as an open NVIDIA Nemotron model, and we train it on fireground radio and calls with residents, so it answers like a firefighter, in a few words. The weights are open, so both run on the one box in the truck.
            </p>
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            {MODELS.map((m) => (
              <div key={m.name} className="card flex flex-wrap items-stretch gap-3 p-5">
                <div className="row flex min-w-[200px] flex-1 flex-col gap-1 px-4 py-3.5">
                  <span className="mono text-[12.5px] text-ink2">NVIDIA · open weights</span>
                  <span className="display text-[20px] font-light">{m.base}</span>
                  <span className="text-[14px] text-ink2">{m.size}</span>
                </div>
                <div className="flex flex-col items-center justify-center gap-1.5 px-1 text-ink2">
                  <Icon.arrowRight />
                  <span className="mono whitespace-nowrap text-[12.5px]">{m.how}</span>
                </div>
                <div className="tint-orange flex min-w-[200px] flex-1 flex-col gap-1 !rounded-[20px] px-4 py-3.5">
                  <span className="mono text-[12.5px] text-orange">Mayday</span>
                  <span className="display flex items-center gap-2.5 text-[20px] font-light">
                    <span className="dot" />
                    {m.name}
                  </span>
                  <span className="text-[14px] text-ink2">{m.job}</span>
                </div>
              </div>
            ))}
          </div>
          <p className="max-w-[780px] text-[15px] leading-relaxed text-ink2">
            Both are LoRA adapters: Seraph Flash was trained on one H200, Seraph 120B on two B200. The training data starts from code: it invents each fire and knows the truth. Nemotron 3.5 Super VL, served on Nebius Token Factory, only turns those facts into spoken lines, so every label is exact.
          </p>
        </section>
      </main>
    </div>
  );
}
