// The building package the whole product runs on: the TU Wien IFC, extracted offline (scripts/make_building.py).
import data from "@/data/building.json";

export type Pt = [number, number];
export interface Loop {
  outer: Pt[];
  holes: Pt[][];
}
export interface Level {
  level: number;
  elevation: number;
  outline: Loop[];
}
export interface Room {
  id: string;
  level: number;
  use: string;
  flat: string | null;
  outdoor: boolean;
  zone: Pt[];
}
export interface Building {
  name: string;
  credit: string;
  pxPerM: number;
  levels: Level[];
  flats: { id: string; level: number }[];
  rooms: Room[];
  stairs: { id: string; zones: { level: number; zone: Pt[] }[] }[];
  entrances: { id: string; level: number; side: string; x: number; y: number }[];
  stats: { levels: number; stairs: number; doors: number; rooms: number };
}

export const building = data as unknown as Building;
export const PX_PER_M = building.pxPerM;
export const FLAT_IDS = building.flats.map((f) => f.id);
export const LEVELS = [...building.levels].sort((a, b) => a.level - b.level);

/** Where the truck stands on the plan frame, with its two anchors (front and rear of the truck). */
export const TRUCK = { x: 720, y: 1000, anchors: [{ x: 590, y: 1000 }, { x: 850, y: 1000 }] as { x: number; y: number }[] };

export const floorShort = (level: number) => (level < 0 ? `−${Math.abs(level)}` : String(level));
export const floorName = (level: number) => (level < 0 ? "Basement" : `Floor ${level}`);

export function centroid(poly: Pt[]): Pt {
  let a = 0;
  let cx = 0;
  let cy = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x0, y0] = poly[i];
    const [x1, y1] = poly[(i + 1) % poly.length];
    const c = x0 * y1 - x1 * y0;
    a += c;
    cx += (x0 + x1) * c;
    cy += (y0 + y1) * c;
  }
  if (Math.abs(a) < 1e-6) return poly[0];
  return [cx / (3 * a), cy / (3 * a)];
}

function area(poly: Pt[]) {
  let a = 0;
  for (let i = 0; i < poly.length; i++) {
    const [x0, y0] = poly[i];
    const [x1, y1] = poly[(i + 1) % poly.length];
    a += x0 * y1 - x1 * y0;
  }
  return Math.abs(a / 2);
}

/** Where a flat's number sits: the middle of its largest indoor room. */
export function flatAnchor(flat: string): { level: number; x: number; y: number } | null {
  const rooms = building.rooms.filter((r) => r.flat === flat && !r.outdoor);
  if (!rooms.length) return null;
  const big = rooms.reduce((m, r) => (area(r.zone) > area(m.zone) ? r : m));
  const [x, y] = centroid(big.zone);
  return { level: big.level, x, y };
}

/** Bounding box of a level's rooms and outline, on the plan frame. */
export function levelBox(level: number) {
  const pts: Pt[] = [];
  const lv = building.levels.find((l) => l.level === level);
  lv?.outline.forEach((o) => pts.push(...o.outer));
  building.rooms.filter((r) => r.level === level && !r.outdoor).forEach((r) => pts.push(...r.zone));
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
}
