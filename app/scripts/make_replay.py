"""Builds data/replay.json: the 2:10 exercise as a file of events in the shared format.

Every position, ladder point and route here is computed by the route finder on the TU Wien package
(code, never a model). Run from the seraph package so its route finder is importable:

    cd <the package that holds the route finder> && uv run python <this repo>/app/scripts/make_replay.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from seraph import building as B

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "building" / "tuwien" / "building.json"
OUT = ROOT / "app" / "data" / "replay.json"

kit = B.load(PACKAGE)
raw = json.loads(PACKAGE.read_text(encoding="utf-8"))
PX_PER_M = raw["model"]["plan_frame"]["px_per_m"]
STAIR_M_PER_LEVEL = 5.0          # walking distance counted for one flight
OUTSIDE = (497.0, 840.0)         # in front of entrance E1, on the plan frame
TRUCK = (720.0, 1000.0)

events: list[dict] = []


def ev(t: float, kind: str, source: str, text: str = "", unit: str | None = None, flat: str | None = None,
       data: dict | None = None, confirmed_by: str | None = None) -> dict:
    e = {"id": "", "t": round(float(t), 1), "kind": kind, "source": source, "unit": unit, "flat": flat,
         "text": text, "data": data or {}, "confirmed_by": confirmed_by}
    events.append(e)
    return e


# --- geometry -------------------------------------------------------------------------------------------------------

def level_of(node: str) -> int | None:
    if node.startswith("level:"):
        return int(node.split(":")[1])
    z = kit.zones.get(node)
    if z:
        return z.level
    if node == "entrance:E1" or node == "outside":
        return 0
    return None


def track(nodes: list[str]) -> list[tuple[int, float, float]]:
    """A node path as waypoints (level, x, y) on the plan frame, door to door on each level."""
    segs: list[list[str]] = [[]]
    for n in nodes:
        segs[-1].append(n)
        if n == "stair:A" and len(segs[-1]) > 1:
            segs.append([n])
    pts: list[tuple[int, float, float]] = []
    for seg in segs:
        real = [n for n in seg if n != "outside"]
        if len(real) < 2 and "outside" not in seg:
            continue
        res = B.plan_path(kit, real) if real else None
        if res:
            poly, _, lvl = res
            if seg[0] == "outside":
                pts.append((0, *OUTSIDE))
            pts += [(lvl, float(x), float(y)) for x, y in poly]
            if seg[-1] == "outside":
                pts.append((0, *OUTSIDE))
        else:
            for n in seg:
                if n == "outside":
                    pts.append((0, *OUTSIDE))
    out: list[tuple[int, float, float]] = []
    for p in pts:
        if not out or out[-1] != p:
            out.append(p)
    return out


def route(src: str, dst: str) -> list[str]:
    res = B.shortest_path(kit, src, dst, [])
    assert res, (src, dst)
    return res[0]


def seg_len(a: tuple[int, float, float], b: tuple[int, float, float]) -> float:
    if a[0] != b[0]:
        return abs(a[0] - b[0]) * STAIR_M_PER_LEVEL
    return math.hypot(b[1] - a[1], b[2] - a[2]) / PX_PER_M


def walk(unit: str, pts: list[tuple[int, float, float]], t0: float, t1: float, step: float = 1.0) -> None:
    """tag.position events along the waypoints between t0 and t1."""
    d = [0.0]
    for a, b in zip(pts, pts[1:]):
        d.append(d[-1] + seg_len(a, b))
    total = d[-1] or 1.0
    t = t0
    while t <= t1 + 1e-6:
        s = (t - t0) / max(t1 - t0, 1e-6) * total
        i = max(k for k in range(len(d)) if d[k] <= s + 1e-9)
        if i >= len(pts) - 1:
            lvl, x, y = pts[-1]
        else:
            a, b = pts[i], pts[i + 1]
            f = (s - d[i]) / max(d[i + 1] - d[i], 1e-9)
            if a[0] != b[0]:
                lvl, x, y = (b if f > 0.5 else a)
            else:
                lvl, x, y = a[0], a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f
        tag(unit, t, lvl, x, y)
        t += step


def tag(unit: str, t: float, lvl: int, x: float, y: float, outside: bool | None = None) -> None:
    if outside is None:
        outside = (round(x), round(y)) in {(round(OUTSIDE[0]), round(OUTSIDE[1])), (round(TRUCK[0]), round(TRUCK[1]))}
    ev(t, "tag.position", "tag", unit=unit,
       data={"level": lvl, "x": round(x, 1), "y": round(y, 1), "inside": not outside})


def hold(unit: str, p: tuple[int, float, float], t0: float, t1: float, outside: bool = False, step: float = 2.0) -> None:
    t = t0
    while t <= t1 + 1e-6:
        tag(unit, t, p[0], p[1], p[2], outside=outside)
        t += step


def turn_word(pts: list[tuple[int, float, float]], i: int) -> str:
    """left or right at waypoint i, seen from above (plan y points to the front)."""
    (_, ax, ay), (_, bx, by), (_, cx, cy) = pts[i - 1], pts[i], pts[i + 1]
    cross = (bx - ax) * (cy - by) - (by - ay) * (cx - bx)
    return "left" if cross < 0 else "right"


def side_of(x: float, y: float) -> tuple[str, float]:
    """front / rear / left / right of the floor outline, and metres in from the nearest outside wall."""
    outer = raw["levels"][3]["outline"][0]["outer"]
    xs, ys = [p[0] for p in outer], [p[1] for p in outer]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    d = {"left": x - x0, "right": x1 - x, "rear": y - y0, "front": y1 - y}
    side = min(d, key=lambda k: d[k])
    return side, round(d[side] / PX_PER_M)


# --- the story ------------------------------------------------------------------------------------------------------

FLATS = ["0.1", "0.2", "1.1", "1.2", "2.1", "2.2", "3.1"]

ev(0, "dispatch", "911", "Fire reported, floor 2",
   data={"building": "tuwien", "address": "[Exercise address]", "caller_floor": 2, "caller_floor_source": "phone height"})

for f in FLATS:
    ev(20, "flat.updated", "call", flat=f, data={"status": "calling"})


def call(flat: str, t: float, turns: list[tuple[float, str, str]]) -> None:
    for dt, who, text in turns:
        ev(t + dt, "call.turn", "call", text, flat=flat, data={"speaker": who})


call("0.2", 23, [(0, "seraph", "Firefighters are on site. Are you inside flat 0.2?"),
                 (4, "resident", "No, we're out. All three of us, across the street.")])
ev(28, "flat.updated", "call", flat="0.2", data={"status": "out", "people": 3})

call("1.1", 24, [(0, "seraph", "Firefighters are on site. Are you inside flat 1.1?"),
                 (5, "resident", "We got out, me and my husband. We're by the trucks.")])
ev(30, "flat.updated", "call", flat="1.1", data={"status": "out", "people": 2})

call("0.1", 25, [(0, "seraph", "Firefighters are on site. Are you inside flat 0.1?"),
                 (6, "resident", "I'm outside. It's just me, I'm out front.")])
ev(32, "flat.updated", "call", flat="0.1", data={"status": "out", "people": 1})

call("2.2", 27, [(0, "seraph", "Firefighters are on site. Which flat are you in?"),
                 (5, "resident", "Two-two, second floor. It's me and my mum, she can't walk."),
                 (10, "seraph", "Stay on the line. Is there smoke in your flat?"),
                 (15, "resident", "Only under the front door.")])
ev(33, "flat.updated", "call", flat="2.2", data={"status": "inside", "people": 2, "cannot_walk": 1})
ev(43, "flat.updated", "call", flat="2.2", data={"status": "inside", "people": 2, "cannot_walk": 1, "smoke": "door"})

call("2.1", 29, [(0, "seraph", "Firefighters are on site. Are you inside flat 2.1?"),
                 (7, "resident", "I'm at work. Nobody's home.")])
ev(37, "flat.updated", "call", flat="2.1", data={"status": "not_home"})

ev(50, "flat.updated", "call", flat="1.2", data={"status": "no_answer"})
ev(50, "flat.updated", "call", flat="3.1", data={"status": "no_answer"})

# Ladder 1 to the balcony of flat 2.2: the ladder point comes from the route finder.
lad = B.ladder_for(kit, "2.16", [])
assert lad
ladder_node, balcony, _ = lad
bz = kit.zones[f"room:{balcony}"]
LADDER_PT = (2, round(bz.center[0], 1), round(bz.center[1], 1))
ev(45, "order.proposed", "seraph", "Ladder 1 to the balcony of flat 2.2", unit="Ladder 1", flat="2.2",
   data={"order": "o1", "reason": "2 inside · 1 can't walk", "reason_source": "call", "ladder_point": ladder_node})
ev(52, "order.confirmed", "command", "Ladder 1 to the balcony of flat 2.2", unit="Ladder 1", flat="2.2",
   data={"order": "o1"}, confirmed_by="Command")
ev(53, "radio.out", "seraph", "Ladder 1 from Mayday: balcony flat 2.2, two inside, one can't walk.",
   unit="Ladder 1", data={"order": "o1"}, confirmed_by="Command")
ev(57, "radio.in", "radio", "Ladder 1 copies. Setting up to the balcony, flat 2.2.", unit="Ladder 1")
hold("Ladder 1", (0, *TRUCK), 54, 58, outside=True)
walk("Ladder 1", [(0, *TRUCK), (0, 960.0, 760.0), (0, 960.0, 300.0), (0, LADDER_PT[1] + 60, LADDER_PT[2] - 90)], 60, 70, step=2.0)
for i in range(len(events) - 1, -1, -1):          # everything Ladder 1 does on the way is outside
    if events[i]["kind"] == "tag.position" and events[i]["unit"] == "Ladder 1":
        events[i]["data"]["inside"] = False
hold("Ladder 1", LADDER_PT, 72, 130, outside=True)

# Engine 2 and Engine 5 go in by the front door.
ev(60, "radio.in", "radio", "Engine 2 and Engine 5 entering, front door.", unit="Engine 2")
e2_up = track(route("outside", "room:3.10"))
walk("Engine 2", e2_up, 60, 78)
hold("Engine 2", e2_up[-1], 80, 90)
e5_up = track(route("outside", "room:1.17"))
walk("Engine 5", e5_up, 60, 74)
hold("Engine 5", e5_up[-1], 76, 94)
ev(76, "radio.in", "radio", "Engine 5, floor 1, flat 1.2 primary search negative.", unit="Engine 5", flat="1.2")
ev(77, "flat.updated", "radio", flat="1.2", unit="Engine 5", data={"status": "searched_empty"})

# A resident still on the line reports a hazard. The lookup is shown to Command only.
ev(80, "call.turn", "call", "There are gas cylinders in the cellar. My neighbour stores them down there.",
   flat="0.1", data={"speaker": "resident"})
cz = kit.zones["room:-1.01"]
ev(81, "hazard", "call", "Gas cylinders in the cellar", flat="0.1",
   data={"hazard": "h1", "what": "Gas cylinders", "where": "Cellar", "level": -1,
         "x": round(cz.center[0], 1), "y": round(cz.center[1], 1), "confirmed": False})
ev(83, "hazard", "web", "Cylinders can explode when heated. Ruptured cylinders may rocket.",
   data={"hazard": "h1", "lookup": {"source": "ERG Guide 115 (PHMSA)"}})
ev(84, "order.proposed", "seraph", "Read to all units: gas cylinders in the cellar",
   data={"order": "o2", "reason": "Reported by a resident", "reason_source": "call", "hazard": "h1"})
ev(88, "order.confirmed", "command", "Read to all units: gas cylinders in the cellar",
   data={"order": "o2"}, confirmed_by="Command")
ev(89, "radio.out", "seraph", "All units from Mayday: gas cylinders in cellar, per resident.",
   data={"order": "o2"}, confirmed_by="Command")

ev(92, "radio.in", "radio", "Engine 2, floor 3 primary complete, flat 3.1 negative.", unit="Engine 2", flat="3.1")
ev(93, "flat.updated", "radio", flat="3.1", unit="Engine 2", data={"status": "searched_empty"})
e2_down = track(route("room:3.10", "room:2.15"))
walk("Engine 2", e2_down, 92, 99)
MAYDAY_PT = e2_down[-1]
hold("Engine 2", MAYDAY_PT, 100, 110, step=1.0)

ev(96, "radio.in", "radio", "Engine 5, floor 1 clear, moving to floor 2.", unit="Engine 5")
e5_to2 = track(route("room:1.17", "corridor:2"))
walk("Engine 5", e5_to2, 96, 104)
hold("Engine 5", e5_to2[-1], 106, 116)

# Mayday.
side, depth = side_of(MAYDAY_PT[1], MAYDAY_PT[2])
ev(100, "radio.in", "radio", "Mayday, Mayday, Mayday. Engine 2, Rodriguez, lost, low air.", unit="Engine 2",
   data={"mayday": True})
ev(100.5, "mayday", "seraph", "Mayday: Engine 2", unit="Engine 2",
   data={"state": "open",
         "lunar": {"location": {"level": 2, "side": side, "depth_m": depth, "flat": "2.2", "source": "tag",
                                "x": MAYDAY_PT[1], "y": MAYDAY_PT[2]},
                   "unit": "Engine 2", "name": "Rodriguez", "air": {"state": "low", "source": "radio"},
                   "resources": "Needs RIT"}})
ev(101, "order.proposed", "seraph", f"Send RIT to floor 2 {side}", unit="Rescue 1",
   data={"order": "o3", "reason": "Mayday, Engine 2", "reason_source": "radio", "mayday": True})

# The way out: route finder, then landmark words built from the same path.
out_nodes = route("room:2.15", "outside")
out_track = track(out_nodes)
on2 = [p for p in out_track if p[0] == 2]
on0 = [p for p in out_track if p[0] == 0]
corr = kit.zones["corridor:2"]
ci = min(range(1, len(on2) - 1), key=lambda i: math.hypot(on2[i][1] - corr.center[0], on2[i][2] - corr.center[1]))
words = f"exit {turn_word(on2, ci)}, stair A, down two, front door"
ev(103, "route", "code", "Way out for Engine 2", unit="Engine 2",
   data={"route": "r1", "nodes": out_nodes, "words": words,
         "paths": [{"level": 2, "points": [[p[1], p[2]] for p in on2]},
                   {"level": 0, "points": [[p[1], p[2]] for p in on0]}],
         "length_m": round(B.path_length(kit, out_nodes))})
ev(103.5, "order.proposed", "seraph", "Read the way out to Engine 2", unit="Engine 2",
   data={"order": "o4", "reason": words[0].upper() + words[1:], "reason_source": "code", "route": "r1", "mayday": True})

ev(107, "order.confirmed", "command", f"Send RIT to floor 2 {side}", unit="Rescue 1", data={"order": "o3"},
   confirmed_by="Command")
ev(108, "radio.out", "seraph", "All units from Mayday: Mayday floor 2, emergency traffic only.",
   data={"order": "o3"}, confirmed_by="Command")
ev(109, "order.confirmed", "command", "Read the way out to Engine 2", unit="Engine 2", data={"order": "o4"},
   confirmed_by="Command")
ev(110, "radio.out", "seraph", f"Engine 2 from Mayday: {words}.", unit="Engine 2", data={"order": "o4"},
   confirmed_by="Command")
ev(112, "radio.in", "radio", "Rescue 1 is RIT, going to floor 2.", unit="Rescue 1")
rit_in = track(route("outside", "corridor:2"))
walk("Rescue 1", rit_in, 108, 118)

walk("Engine 2", out_track, 111, 126)
ev(119, "radio.in", "radio", "Engine 2 at stair A with RIT, coming down.", unit="Engine 2")
rit_out = track(route("corridor:2", "outside"))
walk("Rescue 1", rit_out, 119, 127)
e5_out = track(route("corridor:2", "outside"))
walk("Engine 5", e5_out, 118, 128)

ev(120, "radio.in", "radio", "Ladder 1, two residents out by the balcony, flat 2.2.", unit="Ladder 1", flat="2.2")
ev(121, "flat.updated", "radio", flat="2.2", unit="Ladder 1", data={"status": "out", "people": 2, "cannot_walk": 1})
ev(126.5, "mayday", "tag", "Engine 2 out", unit="Engine 2", data={"state": "closed"})
ev(127, "radio.out", "seraph", "Command from Mayday: Engine 2 out, per tag.", unit="Command")
ev(130, "radio.out", "seraph", "Command from Mayday: all flats accounted for, eight out.", unit="Command")

events.sort(key=lambda e: e["t"])
for i, e in enumerate(events, 1):
    e["id"] = f"e{i:03d}"

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({"building": "tuwien", "duration": 130, "exercise": True, "events": events},
                          ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
kinds: dict[str, int] = {}
for e in events:
    kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
print(len(events), "events", kinds)
print("mayday at", MAYDAY_PT, side, depth, "m in · way out:", words)
print("ladder point", ladder_node, LADDER_PT)
