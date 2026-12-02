"use client";
/* eslint-disable @typescript-eslint/no-explicit-any -- a model answer is untyped JSON: every field is checked before it is used */
// The live path. The exercise file keeps what comes from the scene: calls, radio, tags, Command's taps.
// What the models say is no longer read from the file. Each scene event goes to a Seraph model through /api/model,
// and the answer becomes events here. Code keeps what code owns: positions, the route, and the checks below.
// If no model answers in time, the recorded events for that moment pass through, marked "recorded".
import raw from "@/data/replay.json";
import models from "@/data/models.json";
import { FLAT_IDS, building, flatAnchor, levelBox, PX_PER_M } from "./building";
import { cap, reduce, type Crew, type Ev, type Incident } from "./events";

export const FILE = raw.events as unknown as Ev[];

// ---------- exercise fixtures: who is on each crew, who is listed for each flat ----------
const CREWS: Record<string, string[]> = {
  "Engine 2": ["Lt Becker", "FF Rodriguez", "FF Nowak"],
  "Engine 5": ["Lt Hansen", "FF Okoye", "FF Marsh"],
  "Ladder 1": ["Lt Holm", "FF Okafor", "FF Morales"],
  "Rescue 1": ["Lt Sorensen", "FF Murphy", "FF Lindgren"],
};
const OCCUPANT: Record<string, string> = { "0.1": "Novak", "0.2": "Haas", "1.1": "Berger", "1.2": "Steiner", "2.1": "Wolf", "2.2": "Gruber", "3.1": "Maier" };

// ---------- which recorded events each scene event stands in for ----------
type Job = "call" | "radio" | "speak";
const jobs = new Map<string, Job>(); // scene event -> the model job it starts
const causeOf = new Map<string, string>(); // recorded model event -> the scene event behind it

(function classify() {
  const lastTurn: Record<string, string> = {};
  const lastRadio: Record<string, string> = {};
  const confirmed: Record<string, string> = {};
  let maydayCall: string | null = null;
  for (const e of FILE) {
    switch (e.kind) {
      case "call.turn":
        if (e.data.speaker === "resident" && e.flat) {
          lastTurn[e.flat] = e.id;
          jobs.set(e.id, "call");
        }
        break;
      case "radio.in":
        jobs.set(e.id, "radio");
        if (e.unit) lastRadio[e.unit] = e.id;
        if (e.data.mayday) maydayCall = e.id;
        break;
      case "flat.updated":
        if (e.data.status === "calling" || e.data.status === "no_answer") break; // the phone system, not a model
        if (e.source === "call" && e.flat && lastTurn[e.flat]) causeOf.set(e.id, lastTurn[e.flat]);
        if (e.source === "radio" && e.unit && lastRadio[e.unit]) causeOf.set(e.id, lastRadio[e.unit]);
        break;
      case "hazard":
        if (!e.data.lookup && e.source === "call" && e.flat && lastTurn[e.flat]) causeOf.set(e.id, lastTurn[e.flat]);
        break;
      case "mayday":
        if (e.data.state === "open" && maydayCall) causeOf.set(e.id, maydayCall);
        break;
      case "order.proposed":
        if (e.data.mayday && !e.data.route && maydayCall) causeOf.set(e.id, maydayCall);
        break;
      case "order.confirmed":
        confirmed[e.data.order] = e.id;
        jobs.set(e.id, "speak");
        break;
      case "radio.out":
        if (e.data.order && confirmed[e.data.order]) causeOf.set(e.id, confirmed[e.data.order]);
        break;
    }
  }
})();
const recordedFor = (cause: string) => FILE.filter((e) => causeOf.get(e.id) === cause);
const fileTime = new Map(FILE.map((e) => [e.id, e.t]));
const CLOSING = [...FILE].reverse().find((e) => e.kind === "radio.out" && /all flats accounted for/i.test(e.text)) ?? null;
const COUNT = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];

// ---------- engine ----------
interface By {
  model: string;
  ms: number;
}
interface Result {
  state: "pending" | "live" | "recorded";
  at: number;
  events: Ev[];
}
export interface ModelStatus {
  live: number;
  recorded: number;
  pending: number;
  last: By | null;
}

const results = new Map<string, Result>();
let typed: Ev[] = [];
let typedN = 0;
let epoch = 0;
let version = 0;
let cache: { v: number; list: Ev[] } | null = null;
let status: ModelStatus = { live: 0, recorded: 0, pending: 0, last: null };
let hooks: { now: () => number; changed: () => void } = { now: () => 0, changed: () => {} };

const shown = (t: number) => Math.floor(t * 5) / 5;

function bump() {
  version++;
  status = { ...status };
  hooks.changed();
}

/** Every event the screens may read, in time order: the scene, plus what the models made of it. */
function events(): Ev[] {
  if (cache && cache.v === version) return cache.list;
  const list: Ev[] = [];
  for (const e of FILE) {
    const cause = causeOf.get(e.id);
    if (!cause) {
      list.push(e);
      continue;
    }
    const r = results.get(cause);
    if (!r || r.state === "pending") continue; // held until the model has answered
    if (r.state === "recorded") list.push({ ...e, data: { ...e.data, by: { model: "recorded", ms: 0 } } });
  }
  list.push(...typed);
  for (const r of results.values()) if (r.state === "live") list.push(...r.events);
  const sorted = list
    .map((e, i) => [e, i] as const)
    .sort((a, b) => a[0].t - b[0].t || a[1] - b[1])
    .map((x) => x[0]);
  // the closing line is a count: code reads it off the roster, so it can never disagree with the board
  if (CLOSING) {
    const i = sorted.findIndex((e) => e.id === CLOSING.id);
    const end = reduce(sorted, CLOSING.t);
    if (i >= 0) {
      if (end.tally.unknown || end.tally.inside) sorted.splice(i, 1);
      else sorted[i] = { ...CLOSING, text: `Command from Mayday: all flats accounted for, ${COUNT[end.tally.out] ?? end.tally.out} out.` };
    }
  }
  cache = { v: version, list: sorted };
  return sorted;
}

function start(e: Ev) {
  const mine = epoch;
  results.set(e.id, { state: "pending", at: 0, events: [] });
  status.pending++;
  const settle = (evs: Ev[] | null) => {
    if (mine !== epoch) return; // the replay was restarted while this call was out
    const at = Math.max(shown(hooks.now()), e.t);
    status.pending--;
    if (evs) status.live++;
    else status.recorded++;
    // an event that takes the place of a recorded one keeps its recorded time, however late the answer lands:
    // a Mayday can then never appear after its own end. A new event is stamped when it arrives.
    const stamp = (x: Ev) => ({ ...x, t: fileTime.get(x.id) ?? Math.max(x.t, at) });
    results.set(e.id, evs ? { state: "live", at, events: evs.map(stamp) } : { state: "recorded", at, events: [] });
    bump();
  };
  run(jobs.get(e.id) ?? "radio", e).then(settle, () => settle(null));
}

/** Start the model job of every scene event the clock has passed. */
function pump(now: number) {
  if (typeof window === "undefined") return;
  for (const e of FILE) {
    if (e.t > now) break;
    if (jobs.has(e.id) && !results.has(e.id)) start(e);
  }
}

async function ask(task: keyof typeof models.prompts, user: string): Promise<{ out: Record<string, any>; by: By }> {
  const r = await fetch("/api/model", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task, user }) });
  const j = await r.json();
  if (!j.ok) throw new Error("no model answered");
  const by = { model: j.by.label as string, ms: j.ms as number };
  status.last = by;
  return { out: j.output, by };
}

// ---------- small helpers ----------
const NUM: Record<string, string> = { one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9" };
/** Units named in a transmission, as "Engine 2". */
function unitsIn(text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(/\b(engine|ladder|truck|rescue|squad|battalion)\s+(\d+|one|two|three|four|five|six|seven|eight|nine)\b/gi)) {
    const u = `${cap(m[1].toLowerCase())} ${NUM[m[2].toLowerCase()] ?? m[2]}`;
    if (!out.includes(u)) out.push(u);
  }
  return out;
}
const isMayday = (text: string) => /\bmay\s?day\b/i.test(text);
const int = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? Math.max(0, Math.round(v)) : null);
function canonFlat(v: unknown): string | null {
  const m = String(v ?? "").match(/(\d)\.(\d)/);
  const id = m ? `${m[1]}.${m[2]}` : null;
  return id && FLAT_IDS.includes(id) ? id : null;
}
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const RADIO_SIDE: Record<string, string> = { front: "alpha", left: "bravo", rear: "charlie", right: "delta" };
const plainSides = (s: string) => s.replace(/\balpha\b/gi, "front").replace(/\bbravo\b/gi, "left").replace(/\bcharlie\b/gi, "rear").replace(/\bdelta\b/gi, "right");
const HAZARD_WORDS = /(gas|cylinder|propane|oxygen|acetylene|petrol|gasoline|fuel|chemical|solvent|batter|ammun|firework|explosive)/i;
const pyJson = (o: Record<string, unknown>) => `{${Object.entries(o).map(([k, v]) => `${JSON.stringify(k)}: ${JSON.stringify(v)}`).join(", ")}}`;
const radioClock = (t: number) => {
  const s = 13 * 3600 + Math.floor(t);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(Math.floor(s / 3600))}:${p(Math.floor((s % 3600) / 60))}:${p(s % 60)}`;
};

const mk = (id: string, t: number, kind: Ev["kind"], source: string, unit: string | null, flat: string | null, text: string, data: Record<string, any>): Ev => ({
  id,
  t,
  kind,
  source,
  unit,
  flat,
  text,
  data,
  confirmed_by: null,
});

/** Where a spoken place is on the plan. Code places it; the model only said the words. */
function place(where: string, fallbackLevel = 0): { level: number; where: string; x: number; y: number } {
  const flat = canonFlat(where);
  const a = flat ? flatAnchor(flat) : null;
  if (flat && a) return { level: a.level, where: `Flat ${flat}`, x: a.x, y: a.y };
  const m = where.match(/floor\s*(-?\d+)/i);
  const level = /basement|cellar|garage|parking/i.test(where) ? -1 : m ? Number(m[1]) : fallbackLevel;
  const lv = building.levels.some((l) => l.level === level) ? level : fallbackLevel;
  const b = levelBox(lv);
  return { level: lv, where: lv < 0 ? "Basement" : `Floor ${lv}`, x: (b.x0 + b.x1) / 2, y: (b.y0 + b.y1) / 2 };
}

/** A tag's position in the words a crew uses: which side of the floor it is nearest, and how deep in. */
function fromTag(c: Crew) {
  const b = levelBox(c.level);
  const d: [string, number][] = [
    ["front", b.y1 - c.y],
    ["rear", c.y - b.y0],
    ["left", c.x - b.x0],
    ["right", b.x1 - c.x],
  ];
  const [side, px] = d.reduce((m, x) => (x[1] < m[1] ? x : m));
  return { level: c.level, side, depth_m: Math.max(0, Math.round(px / PX_PER_M)), flat: "", source: "tag", x: c.x, y: c.y };
}

function rosterText(s: Incident): string {
  const flats: string[] = [];
  for (const f of s.flats) {
    if (f.status === "inside") flats.push(`${f.id} call: ${f.people} inside${f.cannotWalk ? `, ${f.cannotWalk} cannot walk` : ""}`);
    else if (f.status === "out") flats.push(`${f.id} call: 0 inside`);
    else if (f.status === "not_home") flats.push(`${f.id} call: not home, empty`);
  }
  const crews = Object.keys(CREWS).map((unit) => {
    const c = s.crews.find((x) => x.unit === unit);
    const pos = c?.inside ? `floor ${c.level}` : "outside";
    const task = unit.startsWith("Rescue") ? "RIT standby" : unit.startsWith("Ladder") ? "ladder" : c?.inside ? "primary search" : "no task";
    return `${unit}: ${pos}, ${task}`;
  });
  return `ROSTER\nFlats: ${[...flats, "others unknown"].join(" | ")}\nCrews:\n${crews.join("\n")}`;
}

// ---------- the three jobs ----------
function run(job: Job, e: Ev): Promise<Ev[]> {
  if (job === "call") return runCall(e);
  if (job === "speak") return runSpeak(e);
  return runRadio(e);
}

/** One resident answer -> Seraph Flash -> the facts of that flat. */
async function runCall(e: Ev): Promise<Ev[]> {
  const flat = e.flat as string;
  const turns: Ev[] = [];
  for (const x of FILE) {
    if (x.kind === "call.turn" && x.flat === flat) turns.push(x);
    if (x.id === e.id) break;
  }
  const incoming = /which flat/i.test(turns[0]?.text ?? "");
  const head = incoming ? "incoming emergency call, flat unknown." : `outgoing to the number listed for flat ${flat} (occupant ${OCCUPANT[flat] ?? "listed"}).`;
  const talk = turns.map((x) => `${x.data.speaker === "seraph" ? "Mayday" : "Resident"}: ${x.text}`).join("\n");
  const { out, by } = await ask("FLASH_CALL", `BUILDING\n${models.brief}\n\nCALL: ${head}\n\nCONVERSATION\n${talk}`);
  const f = (out.facts ?? {}) as Record<string, unknown>;
  const s = reduce(events(), e.t);
  const rec = recordedFor(e.id);
  const evs: Ev[] = [];

  const target = incoming ? canonFlat(f.flat) : flat; // on an incoming call the flat is whatever the caller said
  const cur = s.flats.find((x) => x.id === target);
  if (target && cur) {
    const id = rec.find((x) => x.kind === "flat.updated")?.id ?? `${e.id}-f`;
    const n = int(f.people_inside);
    const cw = int(f.cannot_walk);
    const up = (data: Record<string, any>) => evs.push(mk(id, e.t, "flat.updated", "call", null, target, "", { ...data, by }));
    // people counted inside are shown inside at once: the board never waits for the caller to say the word "inside"
    if (f.status === "inside" || (f.status === "unknown" && (n ?? 0) > 0)) {
      up({ status: "inside", people: n ?? cur.people, cannot_walk: cw ?? cur.cannotWalk, ...(f.smoke === "door" || f.smoke === "inside" ? { smoke: f.smoke } : {}) });
    } else if (f.status === "out") {
      // the caller is a person and is out: at least one. A count once given is never lowered by a later turn.
      up({ status: "out", people: Math.max(1, n ?? 0, cur.status === "out" ? cur.people : 0) });
    } else if (f.status === "not_home") {
      up({ status: "not_home" });
    }
  }

  // a hazard said on the phone lands in the call's notes: code raises the card
  const notes = String(f.notes ?? "").trim();
  if (notes && HAZARD_WORDS.test(notes)) {
    const tpl = rec.find((x) => x.kind === "hazard");
    if (tpl) {
      if (!s.hazards.some((h) => h.id === tpl.data.hazard)) evs.push({ ...tpl, text: `${cap(notes)} in the ${String(tpl.data.where).toLowerCase()}`, data: { ...tpl.data, what: cap(notes), by } });
    } else {
      const p = place(e.text, cur?.level ?? 0);
      const id = `hz-${slug(notes)}-${p.level}`;
      if (!s.hazards.some((h) => h.id === id)) {
        evs.push(mk(`${e.id}-h`, e.t, "hazard", "call", null, flat, `${cap(notes)} in the ${p.where.toLowerCase()}`, { hazard: id, what: cap(notes), where: p.where, level: p.level, x: p.x, y: p.y, confirmed: false, no_lookup: true, by }));
      }
    }
  }
  return evs;
}

/** One transmission -> Seraph Flash -> roster updates, hazards, and the Mayday flag. */
async function runRadio(e: Ev): Promise<Ev[]> {
  const s = reduce(events(), e.t);
  const { out, by } = await ask("RADIO_LISTEN", `BUILDING\n${models.brief}\n\n${rosterText(s)}\n\nTRANSMISSION\n${e.text}`);
  const rec = recordedFor(e.id);
  const speaker = e.unit ?? unitsIn(e.text)[0] ?? null;
  const evs: Ev[] = [];

  // a transmission that names no unit changes nothing on the roster, whatever the model made of it
  if (speaker) {
    const flatEv = (flat: string, data: Record<string, any>) =>
      evs.push(mk(rec.find((x) => x.kind === "flat.updated" && x.flat === flat)?.id ?? `${e.id}-f${flat}`, e.t, "flat.updated", "radio", speaker, flat, "", { ...data, by }));
    const hazardEv = (what: string, whereSaid: string) => {
      const p = place(whereSaid, s.crews.find((c) => c.unit === speaker)?.level ?? 0);
      const id = `hz-${slug(what)}-${slug(p.where)}`;
      if (s.hazards.some((h) => h.id === id) || evs.some((x) => x.data.hazard === id)) return;
      evs.push(mk(`${e.id}-${id}`, e.t, "hazard", speaker, speaker, null, `${cap(what)} in the ${p.where.toLowerCase()}`, { hazard: id, what: cap(what), where: p.where, level: p.level, x: p.x, y: p.y, confirmed: true, no_lookup: true, by }));
    };
    for (const u of Array.isArray(out.updates) ? out.updates : []) {
      if (!u || u.type !== "flat") continue; // crew positions come from the tags, never from words
      const id = canonFlat(u.flat);
      const cur = s.flats.find((x) => x.id === id);
      if (!id || !cur) continue;
      const n = int(u.people);
      if (u.status === "searched_empty") {
        // a search never erases what a call or a rescue already said about a flat
        if (["unknown", "calling", "no_answer"].includes(cur.status)) flatEv(id, { status: "searched_empty" });
      } else if (u.status === "people_found") {
        // the model has no "rescued" status: the crew's own word "out" decides
        if (/\b(out|outside|rescued|removed)\b/i.test(e.text)) flatEv(id, { status: "out", people: n ?? cur.people });
        else flatEv(id, { status: "inside", people: n ?? Math.max(1, cur.people) });
      } else if (u.status === "fire" || u.status === "smoke") {
        hazardEv(u.status, `flat ${id}`);
      }
    }
    const h = out.hazard as { what?: unknown; where?: unknown } | null;
    if (h && typeof h.what === "string" && h.what.trim()) hazardEv(h.what.trim(), String(h.where ?? ""));
  }

  // a Mayday is never missed because of a model: the word itself is enough
  if ((out.mayday === true || isMayday(e.text)) && speaker) evs.push(...(await lunar(e, speaker, s, rec)));
  return evs;
}

/** A Mayday -> Seraph 120B -> the LUNAR report and the order it proposes. The location is the tag's, never the model's. */
async function lunar(e: Ev, speaker: string, s: Incident, rec: Ev[]): Promise<Ev[]> {
  const tpl = rec.find((x) => x.kind === "mayday");
  const crew = s.crews.find((c) => c.unit === speaker);
  const loc = tpl ? tpl.data.lunar.location : crew ? fromTag(crew) : null;
  if (!loc) return []; // no tag for that unit: the radio line stays red, nothing is invented
  const team = CREWS[speaker] ?? [];
  const who = team.map((m) => m.split(" ").pop() as string).find((n) => new RegExp(`\\b${n}\\b`, "i").test(e.text)) ?? "unknown";
  const roster = Object.entries(CREWS).map(([unit, members]) => {
    const c = s.crews.find((x) => x.unit === unit);
    const pos = c?.inside ? `floor ${c.level}` : "outside";
    const task = unit.startsWith("Rescue") ? "RIT standby" : unit.startsWith("Ladder") ? "ladder" : c?.inside ? "primary search" : "no task";
    return `${unit} (${members.join(", ")}): ${pos}, ${task}`;
  });
  const hazards = s.hazards.map((h) => `${h.what.toLowerCase()}, ${h.level < 0 ? "floor -1" : `floor ${h.level}`} (per ${h.per})`);
  const heard = [...events().filter((x) => x.kind === "radio.in" && x.t <= e.t && x.id !== e.id).slice(-3), e].map((x) => `[${radioClock(x.t)}] ${x.text}`);
  const tag = `${speaker} / ${who} (T${10 + Object.keys(CREWS).indexOf(speaker) * 10 + 2}): floor ${loc.level}, ${RADIO_SIDE[loc.side] ?? loc.side} side, ${loc.depth_m} m in, confidence high, 1 s ago`;
  const user = `BUILDING\n${models.brief}\n\nROSTER\n${roster.join("\n")}\n\nHAZARDS\n${hazards.join("\n") || "none"}\n\nRADIO\n${heard.join("\n")}\n\nTAGS\n${tag}`;
  const { out, by } = await ask("MAYDAY_LUNAR", user);
  const L = out.lunar as Record<string, unknown> | undefined;
  if (!L || typeof L !== "object") throw new Error("no LUNAR in the answer");
  const unit = unitsIn(String(L.unit ?? ""))[0] ?? speaker;
  const NEEDS: Record<string, string> = { RIT: "Needs RIT", ladder: "Needs a ladder", hose: "Needs a hose line", unknown: "Not stated" };
  const res = String(L.resources ?? "unknown");
  const evs: Ev[] = [
    mk(tpl?.id ?? `${e.id}-m`, tpl?.t ?? e.t, "mayday", "seraph", unit, null, `Mayday: ${unit}`, {
      state: "open",
      lunar: { location: loc, unit, name: String(L.name ?? "") || "Unknown", air: { state: String(L.air ?? "unknown"), source: "radio" }, resources: NEEDS[res] ?? cap(res) },
      say: out.say,
      by,
    }),
  ];
  const p = out.proposal as { action?: unknown; target?: unknown; needs_confirm?: unknown } | undefined;
  // an order that does not ask for Command's Confirm never reaches the board
  if (p && p.needs_confirm === true && typeof p.action === "string") {
    const target = plainSides(String(p.target ?? ""));
    const text = p.action === "send_rit" ? `Send RIT to ${target}` : `${cap(p.action.replace(/_/g, " "))}: ${target}`;
    const o = rec.find((x) => x.kind === "order.proposed");
    evs.push(o ? { ...o, text, data: { ...o.data, by } } : mk(`${e.id}-o`, e.t, "order.proposed", "seraph", "Rescue 1", null, text, { order: `o-${e.id}`, reason: `Mayday, ${unit}`, reason_source: "radio", mayday: true, by }));
  }
  return evs;
}

/** Command confirmed an order -> Seraph Flash -> the one line that goes out on the radio. */
async function runSpeak(e: Ev): Promise<Ev[]> {
  const all = events();
  const prop = all.find((x) => x.kind === "order.proposed" && x.data.order === e.data.order);
  if (!prop) throw new Error("order not on the board");
  const s = reduce(all, e.t);
  let ev: Record<string, unknown>;
  let to: string;
  if (prop.data.hazard) {
    const h = s.hazards.find((x) => x.id === prop.data.hazard);
    if (!h) throw new Error("hazard not on the board");
    ev = { type: "hazard", what: h.what.toLowerCase(), where: h.level < 0 ? "floor -1" : `floor ${h.level}`, source: h.per };
    to = "All units";
  } else if (prop.data.route) {
    const level = s.mayday?.lunar.location.level ?? s.crews.find((c) => c.unit === prop.unit)?.level;
    if (level == null || !prop.unit) throw new Error("no position for the way out");
    ev = { type: "way_out", unit: prop.unit, from_floor: level, stair: "A", exit: "E1", source: "plan" };
    to = prop.unit;
  } else if (prop.data.mayday) {
    const L = s.mayday?.lunar.location;
    if (!L) throw new Error("no Mayday open");
    to = prop.unit ?? "Rescue 1";
    ev = { type: "action", action: "send_rit", target: `floor ${L.level} ${RADIO_SIDE[L.side] ?? ""}`.trim(), unit: to };
  } else if (prop.flat) {
    const f = s.flats.find((x) => x.id === prop.flat);
    if (!f || f.status !== "inside") throw new Error("the flat is not known to hold anyone");
    ev = { type: "call_report", flat: f.id, status: "inside", people_inside: f.people, cannot_walk: f.cannotWalk, notes: "", source: f.per ?? "call" };
    to = prop.unit ?? "Command";
  } else throw new Error("nothing to say");

  const { out, by } = await ask("RADIO_SPEAK", `BUILDING\n${models.brief}\n\nEVENT\n${pyJson(ev)}\naddressee: ${to}\nconfirmed_by_command: true`);
  const say = typeof out.say === "string" ? out.say.trim() : "";
  // the radio format is checked in code before anything goes out: addressee first, "from Mayday", short
  if (!say.toLowerCase().startsWith(to.toLowerCase()) || !/from mayday/i.test(say) || say.split(/\s+/).length > 15) throw new Error("line off format");
  const tpl = recordedFor(e.id).find((x) => x.kind === "radio.out");
  return [tpl ? { ...tpl, text: say, data: { ...tpl.data, by } } : mk(`${e.id}-r`, e.t, "radio.out", "seraph", prop.unit, null, say, { order: e.data.order, by })];
}

// ---------- what the store uses ----------
export const live = {
  bind(h: { now: () => number; changed: () => void }) {
    hooks = h;
  },
  events,
  pump,
  status: () => status,
  /** A transmission typed on the Board: it goes through the same path as the radio. */
  say(text: string) {
    const line = text.trim().slice(0, 300);
    if (!line) return;
    const e = mk(`u${++typedN}`, shown(hooks.now()), "radio.in", "radio", unitsIn(line)[0] ?? null, null, line, { typed: true, mayday: isMayday(line) });
    typed = [...typed, e];
    jobs.set(e.id, "radio");
    bump();
    start(e);
  },
  reset() {
    epoch++;
    results.clear();
    typed = [];
    status = { live: 0, recorded: 0, pending: 0, last: null };
    bump();
  },
};
