"use client";
// The building, exploded floor by floor, drawn from the IFC package: slabs from the real outlines, ghost walls
// from the rooms, flats filled by status, the stair shaft, crew tags, hazards, the way out and the truck with
// its two anchors. Code places everything here; no model guesses a position.
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Line2 } from "three/examples/jsm/lines/Line2.js";
import { LineGeometry } from "three/examples/jsm/lines/LineGeometry.js";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { CSS2DObject, CSS2DRenderer } from "three/examples/jsm/renderers/CSS2DRenderer.js";
import { building, flatAnchor, floorShort, LEVELS, levelBox, PX_PER_M, TRUCK, type Pt } from "@/lib/building";
import type { Flat, Incident } from "@/lib/events";

const EXPLODE = 4.4; // metres added between floors on top of their real height
const SLAB = 0.28;
const WALL = 1.15;
const ORANGE = 0xff8a1f;
const RED = 0xff2d2d;
const TEAL = 0x2ee6c5;

const box0 = levelBox(0);
const CX = (box0.x0 + box0.x1) / 2;
const CY = (box0.y0 + box0.y1) / 2;
const wx = (x: number) => (x - CX) / PX_PER_M;
const wz = (y: number) => (y - CY) / PX_PER_M;
const BASE = LEVELS[0].elevation;
const levelY = (lv: number) => {
  const i = Math.max(0, LEVELS.findIndex((l) => l.level === lv));
  return LEVELS[i].elevation - BASE + i * EXPLODE;
};
const TOP = levelY(LEVELS[LEVELS.length - 1].level);

function shapeOf(outer: Pt[], holes: Pt[][] = []) {
  const s = new THREE.Shape(outer.map(([x, y]) => new THREE.Vector2(wx(x), -wz(y))));
  for (const h of holes) s.holes.push(new THREE.Path(h.map(([x, y]) => new THREE.Vector2(wx(x), -wz(y)))));
  return s;
}

function loopPoints(poly: Pt[], y: number) {
  const out: number[] = [];
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i];
    const b = poly[(i + 1) % poly.length];
    out.push(wx(a[0]), y, wz(a[1]), wx(b[0]), y, wz(b[1]));
  }
  return out;
}

function dotTexture(kind: "core" | "halo" | "ring" | "hazard" | "anchor") {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d")!;
  if (kind === "halo") {
    const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    r.addColorStop(0, "rgba(255,255,255,0.75)");
    r.addColorStop(0.25, "rgba(255,255,255,0.28)");
    r.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = r;
    g.fillRect(0, 0, 128, 128);
  } else if (kind === "core") {
    g.fillStyle = "#050506";
    g.beginPath();
    g.arc(64, 64, 44, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = "#fff";
    g.beginPath();
    g.arc(64, 64, 34, 0, Math.PI * 2);
    g.fill();
  } else if (kind === "ring") {
    g.strokeStyle = "#fff";
    g.lineWidth = 5;
    g.beginPath();
    g.arc(64, 64, 58, 0, Math.PI * 2);
    g.stroke();
  } else if (kind === "anchor") {
    g.fillStyle = "#fff";
    g.fillRect(34, 34, 60, 60);
  } else {
    g.strokeStyle = "#fff";
    g.lineWidth = 9;
    g.lineJoin = "round";
    g.beginPath();
    g.moveTo(64, 14);
    g.lineTo(116, 108);
    g.lineTo(12, 108);
    g.closePath();
    g.stroke();
    g.fillStyle = "#fff";
    g.fillRect(59, 46, 10, 32);
    g.beginPath();
    g.arc(64, 92, 6, 0, Math.PI * 2);
    g.fill();
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

interface CrewObj {
  group: THREE.Group;
  core: THREE.Sprite;
  halo: THREE.Sprite;
  rings: THREE.Sprite[];
  label: HTMLDivElement;
  target: THREE.Vector3;
  placed: boolean;
}

interface Props {
  incident: Incident;
  onPickFlat?: (flat: string) => void;
  /** shifts the building sideways, as a fraction of the width (positive: to the left) */
  shift?: number;
  /** no labels, no picking: the building as a backdrop */
  quiet?: boolean;
  distance?: number;
  className?: string;
}

export default function Building3D({ incident, onPickFlat, shift = 0, quiet = false, distance = 98, className }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const api = useRef<{ apply: (s: Incident) => void } | null>(null);
  const pick = useRef(onPickFlat);
  pick.current = onPickFlat;
  const latest = useRef(incident);
  latest.current = incident;

  useEffect(() => {
    const el = host.current!;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(30, 1, 0.5, 600);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);
    el.appendChild(renderer.domElement);
    const labels = new CSS2DRenderer();
    labels.domElement.style.cssText = "position:absolute;inset:0;pointer-events:none";
    el.appendChild(labels.domElement);

    const target = new THREE.Vector3(0, TOP * 0.46, 0);
    const az = THREE.MathUtils.degToRad(38);
    const pol = THREE.MathUtils.degToRad(57);
    camera.position.set(
      target.x + distance * Math.sin(pol) * Math.sin(az),
      target.y + distance * Math.cos(pol),
      target.z + distance * Math.sin(pol) * Math.cos(az),
    );
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.copy(target);
    controls.enableDamping = true;
    controls.enablePan = false;
    controls.minDistance = 30;
    controls.maxDistance = 140;
    controls.maxPolarAngle = THREE.MathUtils.degToRad(84);
    // on a phone the page scrolls past the building: the scene does not capture the touch
    const small = window.matchMedia("(max-width: 1023px)").matches;
    controls.enabled = !quiet && !small;
    if (quiet || small) renderer.domElement.style.touchAction = "auto";
    controls.update();

    const fat: LineMaterial[] = [];
    const disposables: { dispose: () => void }[] = [];
    const keep = <T extends { dispose: () => void }>(o: T) => {
      disposables.push(o);
      return o;
    };

    // ---- ground: range rings around the truck ----
    const groundY = levelY(0) - 0.02;
    const tx = wx(TRUCK.x);
    const tz = wz(TRUCK.y);
    const ringMat = keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.07 }));
    for (let r = 5; r <= 60; r += 5) {
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i <= 128; i++) {
        const a = (i / 128) * Math.PI * 2;
        pts.push(new THREE.Vector3(tx + Math.cos(a) * r, groundY, tz + Math.sin(a) * r));
      }
      scene.add(new THREE.Line(keep(new THREE.BufferGeometry().setFromPoints(pts)), ringMat));
    }

    // ---- the truck and its two anchors ----
    const truckGeo = keep(new THREE.EdgesGeometry(new THREE.BoxGeometry(8.4, 2.9, 2.5)));
    const truck = new THREE.LineSegments(
      truckGeo,
      keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55 })),
    );
    truck.position.set(tx, groundY + 1.45, tz);
    scene.add(truck);
    const anchorTex = keep(dotTexture("anchor"));
    const anchors = TRUCK.anchors.map((a) => {
      const s = new THREE.Sprite(keep(new THREE.SpriteMaterial({ map: anchorTex, depthTest: false })));
      s.scale.setScalar(0.9);
      s.position.set(wx(a.x), groundY + 3.1, wz(a.y));
      s.renderOrder = 20;
      scene.add(s);
      return s;
    });
    if (!quiet) {
      const tl = document.createElement("div");
      tl.className = "b3-label";
      tl.textContent = "Truck · 2 anchors";
      const o = new CSS2DObject(tl);
      o.position.set(tx, groundY + 3.2, tz);
      scene.add(o);
    }
    // ranging lines from the anchors to the tag in distress
    const rangeMat = keep(
      new THREE.LineDashedMaterial({ color: 0xffffff, transparent: true, opacity: 0.5, dashSize: 0.6, gapSize: 0.5 }),
    );
    const rangeLines = anchors.map(() => {
      const g = keep(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3(0, 1, 0)]));
      const l = new THREE.Line(g, rangeMat);
      l.visible = false;
      l.frustumCulled = false;
      scene.add(l);
      return l;
    });

    // ---- floors ----
    const capMat = keep(new THREE.MeshBasicMaterial({ color: 0x0c0d0e, transparent: true, opacity: 0.96 }));
    const sideMat = keep(new THREE.MeshBasicMaterial({ color: 0x2c2e2e, transparent: true, opacity: 0.95 }));
    const edgeMat = keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.42 }));
    const roomMat = keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.13 }));
    const wallMat = keep(
      new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.035, side: THREE.DoubleSide, depthWrite: false }),
    );
    const stairMat = keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.7 }));
    const shaftMat = keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.16 }));

    const flatFill = new Map<string, THREE.MeshBasicMaterial>();
    const flatLine = new Map<string, THREE.LineBasicMaterial>();
    const flatLabel = new Map<string, HTMLDivElement>();
    const floorBadge = new Map<number, HTMLDivElement>();
    const pickable: THREE.Mesh[] = [];

    LEVELS.forEach((lv, i) => {
      const y = levelY(lv.level);
      for (const loop of lv.outline) {
        const geo = keep(new THREE.ExtrudeGeometry(shapeOf(loop.outer, loop.holes), { depth: SLAB, bevelEnabled: false }));
        geo.rotateX(-Math.PI / 2);
        const slab = new THREE.Mesh(geo, [capMat, sideMat]);
        slab.position.y = y - SLAB;
        slab.renderOrder = i * 10;
        scene.add(slab);
        const e = new THREE.LineSegments(
          keep(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(loopPoints(loop.outer, y + 0.01), 3))),
          edgeMat,
        );
        e.renderOrder = i * 10 + 1;
        scene.add(e);
      }
      // rooms: floor lines and ghost walls
      const rooms = building.rooms.filter((r) => r.level === lv.level);
      const plain: number[] = [];
      const walls: number[] = [];
      const perFlat = new Map<string, { lines: number[]; shapes: THREE.Shape[]; out: THREE.Shape[] }>();
      for (const r of rooms) {
        const lines = loopPoints(r.zone, y + 0.03);
        if (r.flat) {
          const f = perFlat.get(r.flat) ?? { lines: [], shapes: [], out: [] };
          f.lines.push(...lines);
          (r.outdoor ? f.out : f.shapes).push(shapeOf(r.zone));
          perFlat.set(r.flat, f);
        } else if (!r.outdoor) plain.push(...lines);
        if (!r.outdoor) {
          for (let k = 0; k < r.zone.length; k++) {
            const a = r.zone[k];
            const b = r.zone[(k + 1) % r.zone.length];
            const ax = wx(a[0]);
            const az2 = wz(a[1]);
            const bx = wx(b[0]);
            const bz = wz(b[1]);
            walls.push(ax, y, az2, bx, y, bz, bx, y + WALL, bz, ax, y, az2, bx, y + WALL, bz, ax, y + WALL, az2);
          }
        }
      }
      if (plain.length) {
        const l = new THREE.LineSegments(
          keep(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(plain, 3))),
          roomMat,
        );
        l.renderOrder = i * 10 + 2;
        scene.add(l);
      }
      if (walls.length) {
        const w = new THREE.Mesh(
          keep(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(walls, 3))),
          wallMat,
        );
        w.renderOrder = i * 10 + 4;
        scene.add(w);
      }
      for (const [flat, f] of perFlat) {
        const fill = keep(new THREE.MeshBasicMaterial({ color: ORANGE, transparent: true, opacity: 0, depthWrite: false }));
        const line = keep(new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.13 }));
        flatFill.set(flat, fill);
        flatLine.set(flat, line);
        for (const [shapes, k] of [
          [f.shapes, 1],
          [f.out, 0.45],
        ] as const) {
          if (!shapes.length) continue;
          const geo = keep(new THREE.ShapeGeometry(shapes as THREE.Shape[]));
          geo.rotateX(-Math.PI / 2);
          const m = new THREE.Mesh(geo, fill);
          m.position.y = y + 0.02 * k;
          m.renderOrder = i * 10 + 2;
          m.userData.flat = flat;
          scene.add(m);
          pickable.push(m);
        }
        const l = new THREE.LineSegments(
          keep(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(f.lines, 3))),
          line,
        );
        l.renderOrder = i * 10 + 3;
        scene.add(l);
        const at = flatAnchor(flat);
        if (at && !quiet) {
          const d = document.createElement("div");
          d.className = "b3-flat";
          d.textContent = flat;
          const o = new CSS2DObject(d);
          o.position.set(wx(at.x), y + 0.2, wz(at.y));
          scene.add(o);
          flatLabel.set(flat, d);
        }
      }
      // floor badge at the front left corner
      const b = levelBox(lv.level);
      const d = document.createElement("div");
      d.className = "b3-floor";
      d.textContent = floorShort(lv.level);
      const o = new CSS2DObject(d);
      o.position.set(wx(b.x0) - 2.2, y, wz(b.y1) + 1.2);
      if (!quiet) scene.add(o);
      floorBadge.set(lv.level, d);
    });

    // ---- the stair: bright on each floor, a shaft through all of them ----
    for (const st of building.stairs) {
      const zones = [...st.zones].sort((a, b) => a.level - b.level);
      for (const z of zones) {
        const l = new THREE.LineSegments(
          keep(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(loopPoints(z.zone, levelY(z.level) + 0.05), 3))),
          stairMat,
        );
        l.renderOrder = 60;
        scene.add(l);
      }
      const lo = zones[0];
      const hi = zones[zones.length - 1];
      const shaft: number[] = [];
      for (const [x, y] of lo.zone) shaft.push(wx(x), levelY(lo.level), wz(y), wx(x), levelY(hi.level), wz(y));
      scene.add(
        new THREE.LineSegments(
          keep(new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(shaft, 3))),
          shaftMat,
        ),
      );
    }

    // ---- crews ----
    const coreTex = keep(dotTexture("core"));
    const haloTex = keep(dotTexture("halo"));
    const ringTex = keep(dotTexture("ring"));
    const hazTex = keep(dotTexture("hazard"));
    const crews = new Map<string, CrewObj>();
    function crewObj(unit: string): CrewObj {
      const group = new THREE.Group();
      const halo = new THREE.Sprite(
        new THREE.SpriteMaterial({ map: haloTex, color: ORANGE, transparent: true, opacity: 0.9, depthTest: false, blending: THREE.AdditiveBlending }),
      );
      halo.scale.setScalar(4.6);
      halo.renderOrder = 90;
      const core = new THREE.Sprite(new THREE.SpriteMaterial({ map: coreTex, color: ORANGE, depthTest: false }));
      core.scale.setScalar(1.25);
      core.renderOrder = 92;
      const rings = [0, 1].map(() => {
        const r = new THREE.Sprite(new THREE.SpriteMaterial({ map: ringTex, color: RED, transparent: true, opacity: 0, depthTest: false }));
        r.renderOrder = 91;
        group.add(r);
        return r;
      });
      group.add(halo, core);
      const label = document.createElement("div");
      label.className = "b3-label";
      label.textContent = unit;
      if (!quiet) group.add(new CSS2DObject(label));
      group.visible = false;
      scene.add(group);
      const c = { group, core, halo, rings, label, target: new THREE.Vector3(), placed: false };
      crews.set(unit, c);
      return c;
    }

    // ---- hazards and the way out ----
    const hazards = new Map<string, THREE.Group>();
    let routeKey = "";
    let routeGroup: THREE.Group | null = null;
    function drawRoute(s: Incident) {
      const key = s.route ? s.route.id : "";
      if (key === routeKey) return;
      routeKey = key;
      if (routeGroup) {
        scene.remove(routeGroup);
        routeGroup.traverse((o) => {
          const l = o as Line2;
          if (l.geometry) l.geometry.dispose();
        });
        routeGroup = null;
      }
      if (!s.route) return;
      const g = new THREE.Group();
      const all: number[] = [];
      s.route.paths.forEach((p, k) => {
        const y = levelY(p.level) + 0.16;
        if (k > 0 && all.length) all.push(wx(p.points[0][0]), y, wz(p.points[0][1]));
        for (const [x, yy] of p.points) all.push(wx(x), y, wz(yy));
      });
      for (const [w, o] of [
        [14, 0.2],
        [4.5, 1],
      ] as const) {
        const m = new LineMaterial({ color: TEAL, linewidth: w, transparent: true, opacity: o, depthTest: false });
        m.resolution.set(el.clientWidth, el.clientHeight);
        fat.push(m);
        const line = new Line2(new LineGeometry().setPositions(all), m);
        line.renderOrder = 80;
        g.add(line);
      }
      scene.add(g);
      routeGroup = g;
    }

    function apply(s: Incident) {
      const active = new Set<number>();
      for (const f of s.flats) {
        const fill = flatFill.get(f.id);
        const line = flatLine.get(f.id);
        const lab = flatLabel.get(f.id);
        if (!fill || !line) continue;
        const st: Flat["status"] = f.status;
        let cls = "b3-flat";
        if (st === "inside") {
          fill.color.setHex(ORANGE);
          fill.opacity = 0.92;
          line.color.setHex(ORANGE);
          line.opacity = 0.9;
          cls += " on";
          active.add(f.level);
        } else if (st === "calling") {
          fill.color.setHex(ORANGE);
          fill.opacity = 0.14;
          line.color.setHex(ORANGE);
          line.opacity = 0.85;
          cls += " hot";
        } else if (st === "no_answer") {
          fill.color.setHex(0xffffff);
          fill.opacity = 0.16;
          line.color.setHex(0xffffff);
          line.opacity = 0.75;
          cls += " lit";
          active.add(f.level);
        } else if (st === "unknown") {
          fill.opacity = 0;
          line.color.setHex(0xffffff);
          line.opacity = 0.13;
        } else {
          fill.color.setHex(0xffffff);
          fill.opacity = 0.05;
          line.color.setHex(0xffffff);
          line.opacity = 0.12;
        }
        if (lab) lab.className = cls;
      }
      const seen = new Set<string>();
      for (const c of s.crews) {
        seen.add(c.unit);
        const o = crews.get(c.unit) ?? crewObj(c.unit);
        o.target.set(wx(c.x), levelY(c.level) + 0.55, wz(c.y));
        if (!o.placed) {
          o.group.position.copy(o.target);
          o.placed = true;
        }
        o.group.visible = true;
        const col = c.mayday ? RED : ORANGE;
        (o.core.material as THREE.SpriteMaterial).color.setHex(col);
        (o.halo.material as THREE.SpriteMaterial).color.setHex(col);
        o.halo.scale.setScalar(c.mayday ? 7 : c.inside ? 4.6 : 2.6);
        (o.core.material as THREE.SpriteMaterial).opacity = c.inside ? 1 : 0.75;
        o.group.userData.mayday = c.mayday;
        o.label.className = c.mayday ? "b3-label red" : "b3-label";
        if (c.inside) active.add(c.level);
      }
      for (const [unit, o] of crews) if (!seen.has(unit)) o.group.visible = o.placed = false;

      const ids = new Set(s.hazards.map((h) => h.id));
      for (const h of s.hazards) {
        active.add(h.level);
        if (hazards.has(h.id)) continue;
        const g = new THREE.Group();
        const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: hazTex, depthTest: false }));
        sp.scale.setScalar(1.7);
        sp.renderOrder = 88;
        g.add(sp);
        if (!quiet) {
          const d = document.createElement("div");
          d.className = "b3-label";
          d.textContent = `${h.what} · ${h.where.toLowerCase()}`;
          g.add(new CSS2DObject(d));
        }
        g.position.set(wx(h.x), levelY(h.level) + 0.9, wz(h.y));
        scene.add(g);
        hazards.set(h.id, g);
      }
      for (const [id, g] of hazards) {
        if (ids.has(id)) continue;
        scene.remove(g);
        g.traverse((o) => {
          if (o instanceof CSS2DObject) o.element.remove();
        });
        hazards.delete(id);
      }
      for (const [lv, d] of floorBadge) d.className = active.has(lv) ? "b3-floor on" : "b3-floor";
      drawRoute(s);
    }
    api.current = { apply };
    apply(latest.current);

    // ---- size, picking, loop ----
    function size() {
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h);
      labels.setSize(w, h);
      camera.aspect = w / h;
      if (shift) camera.setViewOffset(w, h, shift * w, 0, w, h);
      camera.updateProjectionMatrix();
      for (const m of fat) m.resolution.set(w, h);
    }
    const ro = new ResizeObserver(size);
    ro.observe(el);
    size();

    const ray = new THREE.Raycaster();
    let down: [number, number] | null = null;
    const onDown = (e: PointerEvent) => (down = [e.clientX, e.clientY]);
    const onUp = (e: PointerEvent) => {
      if (!down || !pick.current) return;
      if (Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
      const r = renderer.domElement.getBoundingClientRect();
      const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      ray.setFromCamera(ndc, camera);
      const hit = ray.intersectObjects(pickable, false)[0];
      if (hit?.object.userData.flat) pick.current(hit.object.userData.flat);
    };
    if (!quiet) {
      renderer.domElement.addEventListener("pointerdown", onDown);
      renderer.domElement.addEventListener("pointerup", onUp);
    }

    let raf = 0;
    const tmp = new THREE.Vector3();
    const tick = (now: number) => {
      raf = requestAnimationFrame(tick);
      const t = now / 1000;
      let distress: THREE.Vector3 | null = null;
      for (const o of crews.values()) {
        if (!o.group.visible) continue;
        o.group.position.lerp(o.target, 0.12);
        const m = !!o.group.userData.mayday;
        o.rings.forEach((r, k) => {
          const ph = (t * 0.75 + k * 0.5) % 1;
          r.scale.setScalar(m ? 1.5 + ph * 7 : 0.001);
          (r.material as THREE.SpriteMaterial).opacity = m ? (1 - ph) * 0.85 : 0;
        });
        if (m) distress = o.group.position;
      }
      rangeLines.forEach((l, k) => {
        l.visible = !!distress;
        if (!distress) return;
        const p = l.geometry.attributes.position as THREE.BufferAttribute;
        tmp.copy(anchors[k].position);
        p.setXYZ(0, tmp.x, tmp.y, tmp.z);
        p.setXYZ(1, distress.x, distress.y, distress.z);
        p.needsUpdate = true;
        l.computeLineDistances();
      });
      controls.update();
      renderer.render(scene, camera);
      labels.render(scene, camera);
    };
    raf = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      renderer.domElement.removeEventListener("pointerdown", onDown);
      renderer.domElement.removeEventListener("pointerup", onUp);
      controls.dispose();
      for (const d of disposables) d.dispose();
      for (const m of fat) m.dispose();
      renderer.dispose();
      el.replaceChildren();
      api.current = null;
    };
  }, [quiet, shift, distance]);

  useEffect(() => {
    api.current?.apply(incident);
  }, [incident]);

  return <div ref={host} className={className} style={{ position: "relative", width: "100%", height: "100%" }} />;
}
