"use client";
// The log: every event up to the clock, newest first, on one rail. Tag samples fold into the moments
// a crew goes inside, changes floor or comes out.
import { useEffect, useMemo, useRef, useState } from "react";
import { cap, clock, flatLine, per, sourceWord, type Ev, type Flat } from "@/lib/events";
import { EVENTS, replay, useReplay } from "@/lib/replay";
import Chrome from "./Chrome";
import Transport from "./Transport";
import { Dashes, Icon } from "./ui";

type Cat = "radio" | "calls" | "tags" | "command";
type NodeKind = "ring" | "seraph" | "command" | "mayday" | "tag" | "route";

export interface TagMoment {
  ev: Ev;
  unit: string;
  kind: "in" | "floor" | "out";
  level: number;
}

const floorWords = (level: number) => (level < 0 ? "basement" : `floor ${level}`);

/** The tag samples that change something: a unit goes inside, changes floor while inside, or comes out. */
export function tagMoments(events: Ev[] = EVENTS): TagMoment[] {
  const state = new Map<string, { inside: boolean; level: number }>();
  const out: TagMoment[] = [];
  for (const e of events) {
    if (e.kind !== "tag.position" || !e.unit) continue;
    const prev = state.get(e.unit);
    const inside = !!e.data.inside;
    const level = Number(e.data.level);
    if (inside && !prev?.inside) out.push({ ev: e, unit: e.unit, kind: "in", level });
    else if (inside && prev && prev.level !== level) out.push({ ev: e, unit: e.unit, kind: "floor", level });
    else if (!inside && prev?.inside) out.push({ ev: e, unit: e.unit, kind: "out", level });
    state.set(e.unit, { inside, level });
  }
  return out;
}

export function tagText(m: TagMoment) {
  if (m.kind === "in") return `${m.unit} inside, ${floorWords(m.level)}`;
  if (m.kind === "out") return `${m.unit} out`;
  return m.level < 0 ? `${m.unit} in the basement` : `${m.unit} on floor ${m.level}`;
}

/** Put the clock on an event. The clock shows fifths of a second, so aim at the middle of the fifth that holds it. */
export function seekTo(t: number) {
  if (t <= 0) replay.seek(0);
  else replay.seek((Math.ceil(t * 5 - 1e-9) + 0.5) / 5);
}

interface Line {
  id: string;
  t: number;
  word: string;
  text: string;
  sub: string | null;
  unit: string | null;
  flat: string | null;
  cat: Cat | null;
  node: NodeKind;
  red: boolean;
  audio: boolean;
}

const dots = (...parts: (string | null | undefined | false)[]) => parts.filter(Boolean).join(" · ") || null;

function buildLines(focus: string | null): Line[] {
  const moments = new Map(tagMoments().map((m) => [m.ev.id, m]));
  const flats = new Map<string, Flat>();
  const lines: Line[] = [];
  for (const e of EVENTS) {
    const word = sourceWord(e);
    const cat: Cat | null = word.startsWith("Radio")
      ? "radio"
      : word === "Call"
        ? "calls"
        : word === "Tag"
          ? "tags"
          : word === "Command" || e.kind === "order.proposed"
            ? "command"
            : null;
    const base = {
      id: e.id,
      t: e.t,
      word,
      unit: e.unit && e.unit !== "Command" ? e.unit : null,
      flat: e.flat,
      cat,
      red: false,
      audio: false,
    };
    const flatWord = e.flat ? `Flat ${e.flat}` : null;
    switch (e.kind) {
      case "dispatch":
        lines.push({ ...base, text: e.text, sub: dots(e.data.address), node: "ring" });
        break;
      case "tag.position": {
        const m = moments.get(e.id);
        if (m) lines.push({ ...base, text: tagText(m), sub: null, node: "tag" });
        // a tag sample the report points at: shown as the log has it
        else if (e.id === focus && e.unit)
          lines.push({ ...base, text: `${e.unit} ${e.data.inside ? "inside" : "outside"}, ${floorWords(Number(e.data.level))}`, sub: null, node: "tag" });
        break;
      }
      case "flat.updated": {
        if (!e.flat) break;
        const prev = flats.get(e.flat);
        const f: Flat = {
          id: e.flat,
          level: prev?.level ?? 0,
          status: e.data.status,
          people: e.data.people ?? prev?.people ?? 0,
          cannotWalk: e.data.cannot_walk ?? prev?.cannotWalk ?? 0,
          smoke: e.data.smoke ?? prev?.smoke ?? null,
          per: e.unit ?? e.source,
          t: e.t,
        };
        flats.set(e.flat, f);
        const smoke =
          f.status === "inside" && f.smoke && f.smoke !== prev?.smoke ? (f.smoke === "door" ? " · smoke at the front door" : ` · smoke: ${f.smoke}`) : "";
        lines.push({ ...base, text: `Flat ${f.id}: ${flatLine(f)}${smoke}`, sub: f.status === "calling" ? null : per(f.per), node: "ring" });
        break;
      }
      case "call.turn": {
        const seraph = e.data.speaker === "seraph";
        lines.push({ ...base, text: e.text, sub: dots(seraph ? "Seraph Flash" : "Resident", flatWord), node: seraph ? "seraph" : "ring", audio: true });
        break;
      }
      case "radio.in":
        lines.push({ ...base, text: e.text, sub: dots(e.unit, flatWord), node: e.data.mayday ? "mayday" : "ring", red: !!e.data.mayday, audio: true });
        break;
      case "radio.out":
        lines.push({
          ...base,
          text: e.text,
          sub: dots(e.unit ? `To ${e.unit}` : "To all units", e.confirmed_by ? `confirmed by ${e.confirmed_by}` : null),
          node: "seraph",
          audio: true,
        });
        break;
      case "order.proposed":
        lines.push({ ...base, text: e.text, sub: dots(e.unit, flatWord, e.data.reason, per(e.data.reason_source ?? null)), node: "seraph" });
        break;
      case "order.confirmed":
        lines.push({ ...base, text: e.text, sub: dots(`Confirmed by ${e.confirmed_by ?? "Command"}`, e.unit, flatWord), node: "command" });
        break;
      case "order.rejected":
        lines.push({ ...base, text: e.text, sub: dots("Rejected by Command", e.unit, flatWord), node: "ring" });
        break;
      case "hazard":
        lines.push({
          ...base,
          text: e.text,
          sub: e.data.lookup ? dots(e.data.lookup.source) : dots(flatWord, e.data.confirmed ? "confirmed by a crew" : "not confirmed by a crew"),
          node: "ring",
        });
        break;
      case "mayday": {
        const L = e.data.lunar;
        lines.push({
          ...base,
          text: e.text,
          sub: L
            ? dots(`Floor ${L.location.level}`, L.location.side, `${L.location.depth_m} m in`, L.name, `${L.air.state} air`, L.resources)
            : dots(per(e.source)),
          node: "mayday",
        });
        break;
      }
      case "route":
        lines.push({ ...base, text: e.text, sub: dots(cap(e.data.words ?? ""), e.data.length_m != null ? `${e.data.length_m} m` : null), node: "route" });
        break;
    }
  }
  return lines;
}

function Node({ kind }: { kind: NodeKind }) {
  if (kind === "mayday") return <span className="dot dot-red" />;
  if (kind === "command") return <span className="h-[18px] w-[18px] rounded-full bg-white" style={{ boxShadow: "0 0 0 4px rgba(255,255,255,0.16)" }} />;
  if (kind === "tag") return <span className="h-2 w-2 rounded-full bg-white/75" />;
  const c = kind === "seraph" ? "#ff8a1f" : kind === "route" ? "#2ee6c5" : "#f4f4f2";
  const ring = kind === "seraph" ? "rgba(255,138,31,0.55)" : kind === "route" ? "rgba(46,230,197,0.55)" : "rgba(255,255,255,0.4)";
  return (
    <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full border-[1.5px]" style={{ borderColor: ring }}>
      <span className="h-[7px] w-[7px] rounded-full" style={{ background: c }} />
    </span>
  );
}

const GRID = "grid grid-cols-[46px_24px_minmax(0,1fr)] gap-x-2.5";

function Row({ l, focused }: { l: Line; focused: boolean }) {
  const tone = l.red ? "tint-red !rounded-[20px]" : focused ? "row !border-white/45 !bg-white/[0.09]" : "border border-transparent";
  return (
    <li id={`line-${l.id}`} className={`${GRID} rise py-1`} aria-current={focused ? "true" : undefined}>
      <time className="mono mt-2.5 text-[13px] leading-6 text-ink2">{clock(l.t)}</time>
      <span className="relative z-10 mt-2.5 flex h-6 w-6 items-center justify-center bg-[#070708]">
        <Node kind={l.node} />
      </span>
      <div className={`flex min-w-0 items-center gap-3 rounded-[20px] px-3.5 py-2.5 ${tone}`}>
        <div className="flex min-w-0 grow flex-col gap-x-3 gap-y-1.5 sm:flex-row sm:items-start">
          <span className="flex-none sm:w-[92px]">
            <span className={`chip ${l.node === "seraph" ? "!text-orange" : ""}`}>{l.word}</span>
          </span>
          <span className="flex min-w-0 grow flex-col gap-0.5">
            <span className="text-[15px] leading-[25px]">{l.text}</span>
            {l.sub ? <span className="text-[13.5px] leading-snug text-ink2">{l.sub}</span> : null}
          </span>
        </div>
        {l.audio ? (
          <button
            type="button"
            className="glass-thin flex h-11 w-11 flex-none items-center justify-center rounded-full text-ink transition-colors hover:bg-white/20"
            aria-label={`Play the ${l.word === "Call" ? "call" : "radio"} at ${clock(l.t)}`}
            onClick={() => seekTo(l.t)}
          >
            <Icon.play size={16} />
          </button>
        ) : null}
      </div>
    </li>
  );
}

const CATS: { id: "all" | Cat; label: string }[] = [
  { id: "all", label: "All" },
  { id: "radio", label: "Radio" },
  { id: "calls", label: "Calls" },
  { id: "tags", label: "Tags" },
  { id: "command", label: "Command" },
];

export default function Timeline({ focus = null }: { focus?: string | null }) {
  const { incident: s, t, playing } = useReplay();
  const [cat, setCat] = useState<"all" | Cat>("all");
  const [picked, setPicked] = useState<string[]>([]);
  const all = useMemo(() => buildLines(focus), [focus]);
  const focused = focus && all.some((l) => l.id === focus) ? focus : null;

  // a link from the report: put the clock on that line
  useEffect(() => {
    const e = focus ? EVENTS.find((x) => x.id === focus) : null;
    if (!e) return;
    replay.pause();
    seekTo(e.t);
  }, [focus]);

  const started = t > 0 || playing || !!focused;
  const upTo = useMemo(() => (started ? all.filter((l) => l.t <= t) : []), [all, started, t]);

  const chips = useMemo(() => {
    const units: string[] = [];
    const flats: string[] = [];
    for (const l of upTo) {
      if (l.unit && !units.includes(l.unit)) units.push(l.unit);
      if (l.flat && !flats.includes(l.flat)) flats.push(l.flat);
    }
    const list = [...units.map((u) => ({ key: `u:${u}`, label: u })), ...flats.sort().map((f) => ({ key: `f:${f}`, label: `Flat ${f}` }))];
    // a filter that is on stays in the row when the clock goes back before its first line
    for (const k of picked) if (!list.some((c) => c.key === k)) list.push({ key: k, label: k.startsWith("u:") ? k.slice(2) : `Flat ${k.slice(2)}` });
    return list;
  }, [upTo, picked]);

  const shown = useMemo(() => {
    const hit = (l: Line, k: string) => {
      const v = k.slice(2);
      if (k.startsWith("u:")) return l.unit === v || l.text.includes(v);
      return l.flat === v || l.text.toLowerCase().includes(`flat ${v}`);
    };
    return upTo.filter((l) => (cat === "all" || l.cat === cat) && (!picked.length || picked.some((k) => hit(l, k)))).reverse();
  }, [upTo, cat, picked]);

  // bring the linked line into view once it is on the rail
  const scrolled = useRef<string | null>(null);
  useEffect(() => {
    if (!focused || scrolled.current === focused) return;
    const el = document.getElementById(`line-${focused}`);
    if (!el) return;
    scrolled.current = focused;
    el.scrollIntoView({ block: "center" });
  });

  const filtered = cat !== "all" || picked.length > 0;

  return (
    <main className="relative min-h-dvh overflow-x-clip bg-ground pb-36">
      <Chrome incident={s} />

      <div className="mx-auto flex w-full max-w-[1040px] flex-col gap-6 px-5 pt-10">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-4">
            <Dashes on={1} />
            <h1 className="display text-[40px] font-light leading-none">Timeline</h1>
          </div>
          {upTo.length ? (
            <span className="text-[15px] text-ink2">
              {filtered ? `${shown.length} of ${upTo.length} lines` : `${upTo.length} lines`}
            </span>
          ) : null}
        </div>

        <div className="flex flex-col items-start gap-2.5">
          <div className="glass-thin seg scroll max-w-full overflow-x-auto" role="group" aria-label="Filter by source">
            {CATS.map((c) => (
              <button key={c.id} type="button" aria-pressed={cat === c.id} onClick={() => setCat(c.id)}>
                {c.label}
              </button>
            ))}
          </div>
          {chips.length ? (
            <div className="glass-thin seg max-w-full flex-wrap !rounded-[28px]" role="group" aria-label="Filter by unit or flat">
              {chips.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  aria-pressed={picked.includes(c.key)}
                  onClick={() => setPicked((p) => (p.includes(c.key) ? p.filter((k) => k !== c.key) : [...p, c.key]))}
                >
                  {c.label}
                </button>
              ))}
            </div>
          ) : null}
        </div>

        <section className="card p-4 sm:p-7" aria-label="Log">
          <div className="relative min-h-[264px]">
            <span aria-hidden="true" className="absolute bottom-0 top-0 border-l border-dashed border-white/25" style={{ left: 67.5 }} />
            {shown.length ? (
              <ol className="relative flex flex-col">
                {shown.map((l) => (
                  <Row key={l.id} l={l} focused={l.id === focused} />
                ))}
              </ol>
            ) : (
              <div className="relative flex flex-col" aria-hidden="true">
                {[0, 1, 2].map((i) => (
                  <div key={i} className={`${GRID} py-8`}>
                    <span />
                    <span className="relative z-10 flex h-6 w-6 items-center justify-center bg-[#070708]">
                      <span className="flex h-[18px] w-[18px] items-center justify-center rounded-full border-[1.5px] border-white/15">
                        <span className="h-[7px] w-[7px] rounded-full bg-white/20" />
                      </span>
                    </span>
                    <span />
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      </div>

      <div className="pointer-events-none fixed inset-x-0 bottom-5 z-30 flex justify-center px-5">
        <div className="scroll pointer-events-auto max-w-full overflow-x-auto rounded-full">
          <Transport />
        </div>
      </div>
    </main>
  );
}
