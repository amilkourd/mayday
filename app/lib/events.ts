// The shared contract: every part of Mayday talks through one event. The roster is built from events,
// the replay is a file of events played on a clock, and the app only reads events.
import { building } from "./building";

export type Kind =
  | "dispatch"
  | "call.turn"
  | "radio.in"
  | "radio.out"
  | "tag.position"
  | "flat.updated"
  | "crew.updated"
  | "order.proposed"
  | "order.confirmed"
  | "order.rejected"
  | "hazard"
  | "mayday"
  | "route";

export interface Ev {
  id: string;
  t: number;
  kind: Kind;
  source: string;
  unit: string | null;
  flat: string | null;
  text: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  data: Record<string, any>;
  confirmed_by: string | null;
}

export type FlatStatus = "unknown" | "calling" | "inside" | "out" | "not_home" | "no_answer" | "searched_empty";

export interface Flat {
  id: string;
  level: number;
  status: FlatStatus;
  people: number;
  cannotWalk: number;
  smoke: string | null;
  per: string | null; // "call", "Engine 5"…
  t: number | null;
}
export interface Crew {
  unit: string;
  level: number;
  x: number;
  y: number;
  inside: boolean;
  enteredAt: number | null;
  leftAt: number | null;
  mayday: boolean;
}
export type Decision = "confirmed" | "rejected";
export interface Order {
  id: string;
  text: string;
  reason: string;
  reasonSource: string;
  unit: string | null;
  flat: string | null;
  mayday: boolean;
  route: string | null;
  hazard: string | null;
  status: "pending" | Decision;
  proposedAt: number;
  decidedAt: number | null;
}
export interface Hazard {
  id: string;
  what: string;
  where: string;
  level: number;
  x: number;
  y: number;
  confirmed: boolean;
  per: string;
  flat: string | null;
  t: number;
  lookup: { source: string; line: string } | null;
  /** reported live: no guide lookup is running for it */
  noLookup: boolean;
}
export interface Lunar {
  location: { level: number; side: string; depth_m: number; flat: string; source: string; x: number; y: number };
  unit: string;
  name: string;
  air: { state: string; source: string };
  resources: string;
}
export interface Mayday {
  unit: string;
  open: boolean;
  t: number;
  closedAt: number | null;
  lunar: Lunar;
}
export interface Route {
  id: string;
  unit: string;
  words: string;
  lengthM: number;
  paths: { level: number; points: [number, number][] }[];
  t: number;
}
export interface RadioLine {
  id: string;
  t: number;
  dir: "in" | "out";
  unit: string | null;
  text: string;
  mayday: boolean;
}
export interface CallTurn {
  id: string;
  t: number;
  speaker: "seraph" | "resident";
  text: string;
}
export interface Incident {
  t: number;
  title: string;
  address: string;
  flats: Flat[];
  crews: Crew[];
  orders: Order[];
  hazards: Hazard[];
  mayday: Mayday | null;
  route: Route | null;
  radio: RadioLine[];
  calls: Record<string, CallTurn[]>;
  tally: { inside: number; out: number; unknown: number; cannotWalk: number };
}

export function reduce(events: Ev[], t: number, decisions: Record<string, { d: Decision; t: number }> = {}): Incident {
  const flats = new Map<string, Flat>(
    building.flats.map((f) => [
      f.id,
      { id: f.id, level: f.level, status: "unknown", people: 0, cannotWalk: 0, smoke: null, per: null, t: null },
    ]),
  );
  const crews = new Map<string, Crew>();
  const orders = new Map<string, Order>();
  const hazards = new Map<string, Hazard>();
  const radio: RadioLine[] = [];
  const calls: Record<string, CallTurn[]> = {};
  let mayday: Mayday | null = null;
  let route: Route | null = null;
  let title = "";
  let address = "";

  for (const e of events) {
    if (e.t > t) break;
    switch (e.kind) {
      case "dispatch":
        title = e.text;
        address = e.data.address ?? "";
        break;
      case "flat.updated": {
        const f = e.flat ? flats.get(e.flat) : null;
        if (!f) break;
        f.status = e.data.status;
        if (e.data.people != null) f.people = e.data.people;
        if (e.data.cannot_walk != null) f.cannotWalk = e.data.cannot_walk;
        if (e.data.smoke != null) f.smoke = e.data.smoke;
        f.per = e.unit ?? e.source;
        f.t = e.t;
        break;
      }
      case "tag.position": {
        if (!e.unit) break;
        const c: Crew = crews.get(e.unit) ?? {
          unit: e.unit,
          level: 0,
          x: 0,
          y: 0,
          inside: false,
          enteredAt: null,
          leftAt: null,
          mayday: false,
        };
        c.level = e.data.level;
        c.x = e.data.x;
        c.y = e.data.y;
        if (e.data.inside && c.enteredAt == null) c.enteredAt = e.t;
        if (!e.data.inside && c.inside) c.leftAt = e.t;
        c.inside = e.data.inside;
        crews.set(e.unit, c);
        break;
      }
      case "call.turn":
        if (e.flat) (calls[e.flat] ??= []).push({ id: e.id, t: e.t, speaker: e.data.speaker, text: e.text });
        break;
      case "radio.in":
      case "radio.out":
        radio.push({
          id: e.id,
          t: e.t,
          dir: e.kind === "radio.in" ? "in" : "out",
          unit: e.unit,
          text: e.text,
          mayday: !!e.data.mayday,
        });
        break;
      case "order.proposed":
        orders.set(e.data.order, {
          id: e.data.order,
          text: e.text,
          reason: e.data.reason ?? "",
          reasonSource: e.data.reason_source ?? "",
          unit: e.unit,
          flat: e.flat,
          mayday: !!e.data.mayday,
          route: e.data.route ?? null,
          hazard: e.data.hazard ?? null,
          status: "pending",
          proposedAt: e.t,
          decidedAt: null,
        });
        break;
      case "order.confirmed":
      case "order.rejected": {
        const o = orders.get(e.data.order);
        if (o && o.status === "pending") {
          o.status = e.kind === "order.confirmed" ? "confirmed" : "rejected";
          o.decidedAt = e.t;
        }
        break;
      }
      case "hazard": {
        const id = e.data.hazard;
        if (e.data.lookup) {
          const h = hazards.get(id);
          if (h) h.lookup = { source: e.data.lookup.source, line: e.text };
        } else {
          hazards.set(id, {
            id,
            what: e.data.what,
            where: e.data.where,
            level: e.data.level,
            x: e.data.x,
            y: e.data.y,
            confirmed: !!e.data.confirmed,
            per: e.source,
            flat: e.flat,
            t: e.t,
            lookup: null,
            noLookup: !!e.data.no_lookup,
          });
        }
        break;
      }
      case "mayday":
        if (e.data.state === "open") {
          mayday = { unit: e.unit ?? "", open: true, t: e.t, closedAt: null, lunar: e.data.lunar };
        } else if (mayday) {
          mayday.open = false;
          mayday.closedAt = e.t;
        }
        break;
      case "route":
        route = {
          id: e.data.route,
          unit: e.unit ?? "",
          words: e.data.words,
          lengthM: e.data.length_m,
          paths: e.data.paths,
          t: e.t,
        };
        break;
    }
    // a decision Command made on this screen, ahead of the recording
    for (const [id, dec] of Object.entries(decisions)) {
      const o = orders.get(id);
      if (o && o.status === "pending" && dec.t <= t && dec.t <= e.t) {
        o.status = dec.d;
        o.decidedAt = dec.t;
      }
    }
  }
  for (const [id, dec] of Object.entries(decisions)) {
    const o = orders.get(id);
    if (o && o.status === "pending" && dec.t <= t) {
      o.status = dec.d;
      o.decidedAt = dec.t;
    }
  }
  if (mayday) {
    const c = crews.get(mayday.unit);
    if (c) c.mayday = mayday.open;
  }

  const list = [...flats.values()];
  const tally = {
    inside: list.filter((f) => f.status === "inside").reduce((n, f) => n + f.people, 0),
    out: list.filter((f) => f.status === "out").reduce((n, f) => n + f.people, 0),
    unknown: list.filter((f) => f.status === "unknown" || f.status === "calling" || f.status === "no_answer").length,
    cannotWalk: list.filter((f) => f.status === "inside").reduce((n, f) => n + f.cannotWalk, 0),
  };
  return {
    t,
    title,
    address,
    flats: list,
    crews: [...crews.values()],
    orders: [...orders.values()],
    hazards: [...hazards.values()],
    mayday,
    route: route && mayday?.open ? route : null,
    radio,
    calls,
    tally,
  };
}

// ---------- words ----------

export const clock = (t: number) => {
  const s = Math.max(0, Math.floor(t));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
};

export const per = (source: string | null) => (source ? `per ${source === "call" ? "call" : source}` : "");

export function flatLine(f: Flat): string {
  switch (f.status) {
    case "calling":
      return "Calling";
    case "inside":
      return `${f.people} inside${f.cannotWalk ? ` · ${f.cannotWalk} can't walk` : ""}`;
    case "out":
      return f.people ? `${f.people} out` : "Out";
    case "not_home":
      return "Not home";
    case "no_answer":
      return "No answer";
    case "searched_empty":
      return "Searched, empty";
    default:
      return "No contact yet";
  }
}

export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function sourceWord(e: Ev): string {
  switch (e.kind) {
    case "dispatch":
      return "911";
    case "call.turn":
      return "Call";
    case "radio.in":
      return "Radio in";
    case "radio.out":
      return "Radio out";
    case "tag.position":
      return "Tag";
    case "flat.updated":
      return e.source === "call" ? "Call" : "Radio in";
    case "order.proposed":
      return "Seraph";
    case "order.confirmed":
    case "order.rejected":
      return "Command";
    case "hazard":
      return e.source === "web" ? "Web" : "Call";
    case "mayday":
      return "Mayday";
    case "route":
      return "Route";
    default:
      return e.source;
  }
}
