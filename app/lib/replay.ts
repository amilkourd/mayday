"use client";
// The replay: the exercise's event file played on a clock. The live incident server will feed the same store.
import { useMemo, useSyncExternalStore } from "react";
import raw from "@/data/replay.json";
import { reduce, type Decision } from "./events";
import { FILE, live } from "./live";

/** The exercise as recorded: what the report, the timeline and the incident list read. */
export const EVENTS = FILE;
export const DURATION: number = raw.duration;

interface Snap {
  t: number;
  playing: boolean;
  speed: number;
  decisions: Record<string, { d: Decision; t: number }>;
  /** bumped each time a model answer lands */
  v: number;
}

let snap: Snap = { t: 0, playing: false, speed: 1, decisions: {}, v: 0 };
const SERVER: Snap = snap;
const listeners = new Set<() => void>();
let precise = 0;
let last = 0;
let timer: ReturnType<typeof setInterval> | null = null;

function set(next: Partial<Snap>) {
  snap = { ...snap, ...next };
  listeners.forEach((l) => l());
}

// A timer, not animation frames: the clock keeps running when the tab is in the background.
function tick() {
  if (!snap.playing) return;
  const now = performance.now();
  const dt = Math.min(1.5, (now - last) / 1000);
  last = now;
  precise = Math.min(DURATION, precise + dt * snap.speed);
  live.pump(precise);
  const shown = Math.floor(precise * 5) / 5;
  if (precise >= DURATION) {
    set({ t: DURATION, playing: false });
    stop();
  } else if (shown !== snap.t) set({ t: shown });
}
function stop() {
  if (timer) clearInterval(timer);
  timer = null;
}

export const replay = {
  play() {
    if (snap.playing) return;
    if (precise >= DURATION) precise = 0;
    last = performance.now();
    set({ playing: true, t: Math.floor(precise * 5) / 5 });
    stop();
    timer = setInterval(tick, 50);
  },
  pause() {
    set({ playing: false });
    stop();
  },
  toggle() {
    if (snap.playing) replay.pause();
    else replay.play();
  },
  seek(t: number) {
    precise = Math.max(0, Math.min(DURATION, t));
    // decisions made on screen after the point we jump back to are forgotten
    const decisions = Object.fromEntries(Object.entries(snap.decisions).filter(([, d]) => d.t <= precise));
    set({ t: Math.floor(precise * 5) / 5, decisions });
    live.pump(precise);
  },
  restart() {
    precise = 0;
    live.reset();
    set({ t: 0, decisions: {} });
    replay.play();
  },
  /** A transmission typed on the Board, sent through the same path as the radio. */
  say(text: string) {
    live.say(text);
  },
  setSpeed(speed: number) {
    set({ speed });
  },
  decide(order: string, d: Decision) {
    set({ decisions: { ...snap.decisions, [order]: { d, t: precise } } });
  },
  /** the precise clock, for anything that animates between ticks */
  now: () => precise,
};

live.bind({ now: () => precise, changed: () => set({ v: snap.v + 1 }) });

if (typeof window !== "undefined") {
  (window as unknown as { __replay: typeof replay }).__replay = replay;
  (window as unknown as { __live: typeof live }).__live = live;
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export function useReplay() {
  const s = useSyncExternalStore(
    subscribe,
    () => snap,
    () => SERVER,
  );
  // s.v changes when a model answer lands: the list of events is then a new one
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const incident = useMemo(() => reduce(live.events(), s.t, s.decisions), [s.t, s.decisions, s.v]);
  return { ...s, incident, duration: DURATION, models: live.status() };
}

/** The whole exercise, reduced to its end: what the report and the incident list read. */
export function useFinal() {
  return useMemo(() => reduce(EVENTS, DURATION), []);
}
