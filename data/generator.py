"""Mayday data generator.

Buildings (TU Wien + procedural layouts), incidents with ground truth (fire origin, smoke spread,
households, crews with surnames, hazards, an optional Mayday, tag positions), and from each incident
candidate examples for the 5 tasks. Labels are computed by code from structured facts; the text
people say comes from verbalize.py (template, or teacher rewrite checked for drift).
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

import verbalize as V
from verbalize import Utt, cap, fill, nw

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
TUWIEN_JSON = REPO / "building" / "tuwien" / "building.json"
PROMPTS_DIR = ROOT / "prompts"
TASKS = ["FLASH_CALL", "RADIO_LISTEN", "RADIO_SPEAK", "MAYDAY_LUNAR", "RECONCILE"]
SIDES = ["alpha", "bravo", "charlie", "delta"]

# Held-out layouts: these layout seeds (and any layout with the same signature) never appear in train.
HELDOUT_LAYOUT_SEEDS = tuple(range(900_001, 900_061))

CREW_TRAIN = ["Rodriguez", "Chen", "Okafor", "Kowalski", "Nguyen", "Murphy", "Schmidt", "Haddad", "Silva",
              "Johansson", "Patel", "Novak", "O'Brien", "Garcia", "Kim", "Brennan", "Russo", "Walsh", "Morales",
              "Lindqvist", "Adeyemi", "Sullivan", "Reyes", "Fischer", "Kaminski", "Duarte", "Moreno", "Petrov",
              "Hughes", "Castillo", "Tanaka", "Dubois", "Ferreira", "Kelly", "Santos", "Mendez", "Jablonski",
              "Price", "Delgado", "Hoffman", "Abbott", "Lozano", "Vasquez", "Gallagher", "Ortiz", "Weber",
              "Bianchi", "Kovac", "Nakamura", "Larsen", "Quinn", "Romero", "Szabo", "Barrett", "Horvat", "Torres",
              "Ward", "Ivanova", "Cruz", "Doyle", "Byrne", "Salazar", "Popescu", "Yilmaz", "Mbeki", "Foster",
              "Grant", "Navarro", "Lambert", "Keane"]
CREW_TEST = ["Okonkwo", "Brandt", "Valdez", "Moretti", "Lindgren", "Achebe", "Kozlov", "Riordan", "Ibarra",
             "Takahashi", "Novotny", "Fitzgerald", "Aguilar", "Holm", "Mwangi", "Sorensen", "Castellano",
             "Draper", "Albrecht", "Quintero"]
RES_TRAIN = ["Huber", "Gruber", "Wagner", "Bauer", "Pichler", "Steiner", "Moser", "Mayer", "Hofer", "Leitner",
             "Berger", "Fuchs", "Eder", "Schwarz", "Brown", "Smith", "Johnson", "Miller", "Davis", "Wilson",
             "Anderson", "Taylor", "Thomas", "Martin", "Lee", "Walker", "Hall", "Allen", "Young", "King",
             "Wright", "Lopez", "Hill", "Scott", "Green", "Adams", "Baker", "Nelson", "Carter", "Mitchell",
             "Perez", "Roberts", "Turner", "Phillips", "Campbell", "Parker", "Evans", "Edwards", "Collins"]
RES_TEST = ["Hackl", "Wimmer", "Brunner", "Lang", "Aigner", "Ortega", "Jenkins", "Bishop", "Fleming", "Okeke",
            "Haas", "Wieser", "Sauer", "Ramirez", "Coleman"]

ENGINES = [f"Engine {i}" for i in range(1, 10)]
LADDERS = ["Ladder 1", "Ladder 2", "Ladder 3", "Truck 1"]
RESCUES = ["Rescue 1", "Squad 1"]


# =============================================================================================
# Buildings
# =============================================================================================
@dataclass
class Flat:
    id: str
    floor: int
    side: str
    balcony: bool
    pos: int


@dataclass
class Building:
    id: str
    label: str
    style: str                    # dot | letter | number | apartment | tuwien
    ground: int
    top: int
    basement: bool
    basement_rooms: list
    flats: list
    stairs: list                  # [(id, side)]
    exits: list                   # [dict(id, side, floor, desc)]
    balcony_sides: list
    ladder_hi: int
    fpf: int
    first_res: int
    pos_sides: list
    heldout: bool = False
    signature: tuple = ()

    def floors(self) -> list:
        return ([-1] if self.basement else []) + list(range(self.ground, self.top + 1))

    def flat(self, fid: str) -> Flat:
        return self._idx[fid]

    def flats_on(self, fl: int) -> list:
        return [f for f in self.flats if f.floor == fl]

    def __post_init__(self):
        self._idx = {f.id: f for f in self.flats}

    def brief(self) -> str:
        bas = f", basement -1 ({', '.join(self.basement_rooms)})" if self.basement else ", no basement"
        head = f"Building {self.id}: {self.label}, floors {self.ground}-{self.top} ({self.ground} = ground){bas}."
        if self.style == "tuwien":
            per = []
            for fl in range(self.ground, self.top + 1):
                per.append(f"floor {fl}: " + ", ".join(f"{f.id} {f.side}" for f in self.flats_on(fl)))
            flats = "Flats: " + "; ".join(per) + "."
        else:
            fl_rng = f"floors {self.first_res}-{self.top}" if self.top > self.first_res else f"floor {self.top}"
            if self.style == "apartment":
                per = []
                for fl in range(self.first_res, self.top + 1):
                    ids = [f.id for f in self.flats_on(fl)]
                    per.append(f"floor {fl}: {ids[0]}-{ids[-1]}")
                pos = ", ".join(self.pos_sides)
                flats = (f"Flats: apartments numbered 1-{len(self.flats)}, {self.fpf} per floor, {fl_rng} "
                         f"({'; '.join(per)}); positions on each floor in order: {pos}.")
            else:
                ex = self.flats_on(self.top)[min(1, self.fpf - 1)].id
                pat = {"dot": "floor.position", "letter": "floor + letter", "number": "floor + 2-digit position"}[self.style]
                sfx = [self._suffix(f) for f in self.flats_on(self.top)]
                pos = ", ".join(f"{s} {self.pos_sides[i]}" for i, s in enumerate(sfx))
                flats = f"Flats: {fl_rng}, {self.fpf} per floor, named {pat} (e.g. {ex}); positions: {pos}."
            if self.first_res > self.ground:
                flats += " Ground floor: lobby, no flats."
        if len(self.stairs) == 1:
            stairs = f"Stairs: {self.stairs[0][0]} only ({self.stairs[0][1]} side)."
        else:
            stairs = "Stairs: " + ", ".join(f"{s} ({side} side)" for s, side in self.stairs) + "."
        exits = "Exits: " + ", ".join(f"{e['id']} {e['desc']} ({e['side']}, floor {e['floor']})" for e in self.exits) + "."
        if self.style == "tuwien":
            lad = f"Ladder access: balconies, floors {self.ground + 1}-{self.ladder_hi}."
        else:
            lad = (f"Ladder access: balconies on {', '.join(self.balcony_sides)} side, floors "
                   f"{max(self.first_res, self.ground + 1)}-{self.ladder_hi}.")
        return "\n".join([head, flats, stairs + " " + exits, lad])

    def _suffix(self, f: Flat) -> str:
        if self.style == "dot":
            return "." + f.id.split(".")[1]
        if self.style == "letter":
            return f.id[-1]
        if self.style == "number":
            return f.id[-2:]
        return f.id


def floor_step(bld: "Building", fl: int, k: int) -> int:
    """The floor k levels above (k<0: below) fl, clamped to the building's real floors."""
    fls = bld.floors()
    i = fls.index(fl) if fl in fls else 0
    return fls[max(0, min(len(fls) - 1, i + k))]


TUWIEN_SIDES = {"0.1": "bravo", "0.2": "delta", "1.1": "bravo", "1.2": "delta", "2.1": "bravo", "2.2": "delta",
                "3.1": "delta"}


def load_tuwien() -> Building:
    b = json.loads(TUWIEN_JSON.read_text())
    ladder_levels = sorted(int(k) for k in b["model"]["ladder_points"])
    flats = []
    for u in b["units"]:
        if u["level"] < 0 or u.get("label") != "Logement":
            continue
        fid = u["id"].lstrip("U")
        flats.append(Flat(fid, u["level"], TUWIEN_SIDES[fid], u["level"] in ladder_levels, len(flats)))
    levels = sorted(l["level"] for l in b["levels"])
    stair = b["stairs"][0]["id"]
    exits = []
    for e in b["entrances"]:
        side = {"front": "alpha", "left": "bravo", "rear": "charlie", "right": "delta"}[e["side"]]
        desc = "front door" if e["id"] == "E1" else "garage ramp"
        exits.append({"id": e["id"], "side": side, "floor": e["level"], "desc": desc})
    return Building(id="tuwien", label="TU Wien demo building, residential", style="tuwien", ground=0,
                    top=max(levels), basement=min(levels) < 0,
                    basement_rooms=["cellars", "garage", "stroller room", "electrical room"],
                    flats=flats, stairs=[(stair, "alpha")], exits=exits, balcony_sides=["bravo", "delta"],
                    ladder_hi=max(ladder_levels), fpf=2, first_res=0, pos_sides=["bravo", "delta"],
                    signature=("tuwien",))


def gen_building(layout_seed: int, heldout: bool = False) -> Building:
    rng = random.Random(f"layout|{layout_seed}")
    style = rng.choice(["dot", "letter", "number", "apartment"])
    ground = 0 if style == "dot" else 1 if style in ("letter", "number") else rng.choice([0, 1])
    storeys = rng.randint(2, 12)
    top = ground + storeys - 1
    basement = rng.random() < 0.6
    fpf = rng.randint(2, 8)
    ground_flats = storeys <= 3 or rng.random() < 0.5
    first_res = ground if ground_flats else ground + 1
    rot = rng.randrange(4)
    pos_sides = [SIDES[(int(i * 4 / fpf) + rot) % 4] for i in range(fpf)]
    n_stairs = 1 if (storeys <= 3 or (fpf <= 4 and rng.random() < 0.7)) else 2
    stairs = [("A", "alpha")] if n_stairs == 1 else [("A", "alpha"), ("B", "charlie")]
    balcony_sides = sorted(rng.sample(SIDES, rng.choice([1, 2, 2, 3])), key=SIDES.index)
    ladder_hi = min(top, ground + 7)
    flats, seq = [], 0
    for fl in range(first_res, top + 1):
        for i in range(fpf):
            seq += 1
            if style == "dot":
                fid = f"{fl}.{i + 1}"
            elif style == "letter":
                fid = f"{fl}{'ABCDEFGH'[i]}"
            elif style == "number":
                fid = f"{fl}{i + 1:02d}"
            else:
                fid = str(seq)
            bal = pos_sides[i] in balcony_sides and ground + 1 <= fl <= ladder_hi
            flats.append(Flat(fid, fl, pos_sides[i], bal, i))
    exits = [{"id": "E1", "side": "alpha", "floor": ground, "desc": "front door"}]
    if rng.random() < 0.5:
        exits.append({"id": f"E{len(exits) + 1}", "side": "charlie", "floor": ground, "desc": "rear door"})
    if basement and rng.random() < 0.6:
        exits.append({"id": f"E{len(exits) + 1}", "side": rng.choice(["bravo", "delta"]), "floor": -1,
                      "desc": "garage ramp"})
    rooms = ["garage", "cellars", "bike room", "boiler room", "storage rooms", "electrical room"]
    basement_rooms = sorted(rng.sample(rooms, rng.choice([2, 3])), key=rooms.index) if basement else []
    sig = (style, ground, top, basement, fpf, n_stairs, first_res)
    return Building(id=f"gen-{layout_seed}", label="residential", style=style, ground=ground, top=top,
                    basement=basement, basement_rooms=basement_rooms, flats=flats, stairs=stairs, exits=exits,
                    balcony_sides=balcony_sides, ladder_hi=ladder_hi, fpf=fpf, first_res=first_res,
                    pos_sides=pos_sides, heldout=heldout, signature=sig)


HELDOUT_SIGNATURES = {gen_building(s, True).signature for s in HELDOUT_LAYOUT_SEEDS}


def train_layout_seed(rng: random.Random) -> int:
    while True:
        s = rng.randrange(1, 899_999)
        if gen_building(s).signature not in HELDOUT_SIGNATURES:
            return s


# =============================================================================================
# Incidents (ground truth)
# =============================================================================================
REL_SINGLE = ["my husband", "my wife", "my son", "my daughter", "my mother", "my father", "my grandmother",
              "my grandfather", "my brother", "my sister", "my roommate", "my friend", "my partner"]
REL_ELDER = {"my mother", "my father", "my grandmother", "my grandfather"}
REL_GROUP = [("my two kids", 2), ("my three kids", 3), ("my parents", 2), ("the twins", 2), ("my two children", 2)]


@dataclass
class Household:
    flat: Flat
    surname: str
    caller_status: str            # inside | out | not_home (the person we talk to)
    caller_cw: bool               # caller inside and cannot walk
    others: list                  # [(phrase, count, cannot_walk_count)] people inside other than the caller
    pets: list
    oxygen: bool
    wheelchair: bool
    smoke: str                    # none | door | inside (at the flat)
    at_window: bool
    listed: bool                  # on the occupant phone list
    list_wrong: bool              # phone list has the wrong flat number
    nonnative: bool
    panic: float

    @property
    def people_inside(self) -> int:
        return (1 if self.caller_status == "inside" else 0) + sum(c for _, c, _ in self.others)

    @property
    def cannot_walk(self) -> int:
        return (1 if self.caller_cw else 0) + sum(k for _, _, k in self.others)

    def notes(self) -> list:
        items = []
        if self.oxygen:
            items.append("oxygen tank")
        if self.wheelchair:
            items.append("wheelchair")
        items += self.pets
        return items


NOTE_ORDER = ["oxygen tank", "wheelchair", "dog", "cat", "bird"]


@dataclass
class FF:
    name: str
    unit: str
    rank: str
    tag: str


@dataclass
class Crew:
    unit: str
    members: list
    floor: int | None
    side: str | None
    task: str | None


@dataclass
class Incident:
    id: str
    split: str
    building: Building
    seed: int
    fire_kind: str                # flat | basement
    fire_flat: Flat | None
    fire_floor: int
    fire_room: str
    households: dict
    crews: list
    hazards: list                 # [dict(what, where, source, room)]
    mayday: dict | None
    clock: int                    # seconds since midnight at dispatch
    crew_names: list = field(default_factory=list)

    def crew(self, unit: str) -> Crew:
        return next(c for c in self.crews if c.unit == unit)

    def ff_by_name(self, name: str) -> FF:
        return next(m for c in self.crews for m in c.members if m.name == name)

    def ts(self, t: int) -> str:
        s = (self.clock + t) % 86400
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _others(rng: random.Random, n_max: int, cw_bias: float) -> list:
    out = []
    n = rng.choice([0, 0, 1, 1, 1, 2, 2, 3])
    n = min(n, n_max)
    used = set()
    while sum(c for _, c, _ in out) < n:
        if rng.random() < 0.2 and n - sum(c for _, c, _ in out) >= 2:
            ph, c = rng.choice(REL_GROUP)
            if ph in used or c > n - sum(x for _, x, _ in out):
                continue
            cw = 0
            if ph == "my parents" and rng.random() < cw_bias:
                cw = rng.choice([1, 2])
            out.append((ph, c, cw))
            used.add(ph)
        else:
            ph = rng.choice(REL_SINGLE)
            if ph in used:
                continue
            cw = 1 if (ph in REL_ELDER and rng.random() < cw_bias * 1.6) else 0
            out.append((ph, 1, cw))
            used.add(ph)
    return out


def gen_incident(bld: Building, seed: int, split: str, force_mayday: bool | None = None) -> Incident:
    rng = random.Random(f"incident|{bld.id}|{seed}")
    test = split != "train"
    crew_pool = CREW_TEST + CREW_TRAIN[:20] if test else CREW_TRAIN
    res_pool = RES_TEST + RES_TRAIN[:15] if test else RES_TRAIN
    night = rng.random() < 0.55
    # fire origin
    if bld.basement and rng.random() < 0.18:
        fire_kind, fire_flat, fire_floor = "basement", None, -1
        fire_room = rng.choice(bld.basement_rooms)
    else:
        fire_kind = "flat"
        fire_flat = rng.choice(bld.flats)
        fire_floor, fire_room = fire_flat.floor, rng.choice(["kitchen", "living room", "bedroom"])
    # households and smoke
    households = {}
    surnames = rng.sample(res_pool, k=min(len(res_pool), len(bld.flats)))
    for i, f in enumerate(bld.flats):
        if rng.random() < 0.12:
            continue                          # vacant
        if fire_kind == "flat" and f.id == fire_flat.id:
            smoke = "inside"
        else:
            d = f.floor - fire_floor
            if d == 0:
                p_in, p_door = 0.12, 0.5
            elif d > 0:
                p_in, p_door = max(0.02, 0.18 - 0.05 * d), max(0.1, 0.45 - 0.08 * d)
            else:
                p_in, p_door = 0.0, 0.05
            r = rng.random()
            smoke = "inside" if r < p_in else "door" if r < p_in + p_door else "none"
        p_home = 0.85 if night else 0.5
        st = rng.choices(["inside", "out", "not_home"], [p_home * 0.75, p_home * 0.25, 1 - p_home])[0]
        cw_bias = 0.18
        others = _others(rng, 4, cw_bias)
        if st == "inside":
            caller_cw = rng.random() < 0.06
        else:
            caller_cw = False
            if rng.random() < 0.45:
                others = []
        pets = [p for p in ["dog", "cat", "bird"] if rng.random() < {"dog": 0.15, "cat": 0.12, "bird": 0.03}[p]]
        has_cw = caller_cw or any(k for _, _, k in others)
        oxygen = rng.random() < (0.25 if has_cw else 0.04)
        wheelchair = has_cw and rng.random() < 0.4
        inside_n = (1 if st == "inside" else 0) + sum(c for _, c, _ in others)
        at_window = inside_n > 0 and smoke == "inside" and f.floor > bld.ground and rng.random() < 0.5
        households[f.id] = Household(
            flat=f, surname=surnames[i % len(surnames)], caller_status=st, caller_cw=caller_cw, others=others,
            pets=pets, oxygen=oxygen, wheelchair=wheelchair, smoke=smoke, at_window=at_window,
            listed=rng.random() < 0.85, list_wrong=rng.random() < 0.1, nonnative=rng.random() < 0.4,
            panic=rng.random())
    # crews
    units = rng.sample(ENGINES, rng.choice([2, 2, 3, 3, 4])) + rng.sample(LADDERS, rng.choice([1, 1, 2]))
    if rng.random() < 0.6:
        units.append(rng.choice(RESCUES))
    names = rng.sample(crew_pool, k=min(len(crew_pool), 4 * len(units)))
    crews, ni, tag = [], 0, rng.randrange(1, 40)
    above = floor_step(bld, fire_floor, 1)
    for u in units:
        k = rng.choice([3, 3, 4]) if not u.startswith("Battalion") else 1
        mem = []
        for j in range(k):
            mem.append(FF(names[ni], u, "Lt" if j == 0 else "FF", f"T{tag:02d}"))
            ni += 1
            tag += 1
        crews.append(Crew(u, mem, None, None, None))
    eng = [c for c in crews if c.unit.startswith("Engine")]
    lad = [c for c in crews if c.unit.startswith(("Ladder", "Truck"))]
    res = [c for c in crews if c.unit in RESCUES]
    fside = fire_flat.side if fire_flat else rng.choice(SIDES)
    eng[0].floor, eng[0].side, eng[0].task = fire_floor, fside, "fire attack"
    if len(eng) > 1:
        eng[1].floor, eng[1].side, eng[1].task = above, rng.choice(SIDES), "primary search"
    for c in eng[2:]:
        c.floor, c.side, c.task = rng.choice([fire_floor, above, bld.ground]), rng.choice(SIDES), rng.choice(
            ["primary search", "fire attack", None])
    for c in lad:
        if rng.random() < 0.5:
            c.floor, c.side, c.task = None, rng.choice(bld.balcony_sides), "ladder"
        else:
            c.floor, c.side, c.task = floor_step(bld, fire_floor, rng.choice([0, 1, 2])), rng.choice(SIDES), "primary search"
    for c in res:
        c.floor, c.side, c.task = None, "alpha", None          # RIT standby outside
    # hazards
    hazards = []
    if bld.basement and rng.random() < 0.45:
        what, room = rng.choice([("gas cylinders", "garage"), ("e-bike batteries", "bike room"),
                                 ("fuel cans", "garage"), ("paint and solvents", "storage room")])
        hazards.append({"what": what, "where": "floor -1", "room": room})
    oxy = [h for h in households.values() if h.oxygen]
    if oxy and rng.random() < 0.5:
        hazards.append({"what": "oxygen tank", "where": f"flat {oxy[0].flat.id}", "room": "flat"})
    if rng.random() < 0.2:
        f = rng.choice([f for f in bld.flats if f.balcony] or bld.flats)
        hazards.append({"what": "propane tank", "where": f"flat {f.id}", "room": "balcony"})
    if rng.random() < 0.2 and fire_floor >= bld.ground:
        hazards.append({"what": rng.choice(["ceiling sagging", "weak floor"]), "where": f"floor {fire_floor}",
                        "room": "floor"})
    if rng.random() < 0.08:
        hazards.append({"what": "power lines down", "where": "alpha side", "room": "outside"})
    for h in hazards:
        h["source"] = rng.choice([c.unit for c in crews if c.task] or [crews[0].unit])
    # mayday
    has_mayday = force_mayday if force_mayday is not None else rng.random() < 0.5
    mayday = None
    if has_mayday:
        inside_crews = [c for c in crews if c.floor is not None and c.task in ("fire attack", "primary search")]
        c = rng.choice(inside_crews or eng)
        if c.floor is None:
            c.floor, c.side = fire_floor, fside
        ff = rng.choice(c.members)
        cause = rng.choices(["lost", "trapped", "pinned", "fell", "entangled", "window", "water", "none"],
                            [20, 14, 8, 8, 6, 10, 8, 12])[0]
        air = rng.choices(["low", "out", "ok", "unknown"], [40, 15, 15, 30])[0]
        if cause == "none" and air == "unknown":
            air = "low"
        resources = {"lost": "RIT", "trapped": "RIT", "pinned": "RIT", "fell": "RIT", "entangled": "RIT",
                     "window": "ladder", "water": "hose", "none": "unknown"}[cause]
        mfloor = c.floor if cause != "fell" else floor_step(bld, c.floor, -1)
        mayday = {"ff": ff, "crew": c, "floor": mfloor, "side": c.side or rng.choice(SIDES),
                  "depth": rng.randint(2, 15), "cause": cause, "air": air, "resources": resources}
    inc = Incident(id=f"{split}-{bld.id}-{seed}", split=split, building=bld, seed=seed, fire_kind=fire_kind,
                   fire_flat=fire_flat, fire_floor=fire_floor, fire_room=fire_room, households=households,
                   crews=crews, hazards=hazards, mayday=mayday, clock=rng.randrange(0, 86400))
    inc.crew_names = [m.name for c in crews for m in c.members]
    return inc


# =============================================================================================
# Shared text helpers
# =============================================================================================
def where_say(where: str) -> str:
    """Spoken form of a canonical 'where' in Mayday's own transmissions."""
    if where == "floor -1":
        return "basement"
    return where


def floor_say(fl: int) -> str:
    return "basement" if fl < 0 else f"floor {fl}"


def roster_crews(inc: Incident, with_members: bool = True) -> str:
    lines = []
    for c in inc.crews:
        pos = "outside" if c.floor is None else f"floor {c.floor}"
        if c.side:
            pos += f" {c.side}"
        task = c.task or ("RIT standby" if c.unit in RESCUES else "no task")
        mem = (" (" + ", ".join(f"{m.rank} {m.name}" for m in c.members) + ")") if with_members else ""
        lines.append(f"{c.unit}{mem}: {pos}, {task}")
    return "\n".join(lines)


def level_for(rng: random.Random, split: str) -> str:
    return rng.choices(["clean", "light", "heavy"], [0.25, 0.45, 0.30])[0]


def ex(task: str, inc: Incident, user_tpl: str, utts: list, truth: dict, check: dict | None = None) -> dict:
    return {"task": task, "inc": inc, "user_tpl": user_tpl, "utts": utts, "truth": truth, "check": check or {}}


def ph(i: int) -> str:
    return f"⟦{i}⟧"


# =============================================================================================
# FLASH_CALL
# =============================================================================================
Q = {"flat": "What is your flat number?",
     "status": "Are you inside the building now?",
     "people_in": "How many people are in the flat?",
     "people_out": "Is anyone still inside the flat?",
     "walk": "Can everyone inside walk?",
     "smoke": "Is there smoke in the flat?",
     "notes": "Any pets or oxygen tanks inside?"}
ADV_SITE, ADV_LINE, ADV_DOOR, ADV_WINDOW = ("Firefighters are on site.", "Stay on the line.",
                                            "Keep the door closed.", "Go to a window and stay low.")


def next_slot(k: dict) -> str | None:
    if k["flat"] is None:
        return "flat"
    if k["status"] is None:
        return "status"
    if k["people"] is None:
        return "people"
    if k["people"] > 0 and k["cw"] is None:
        return "walk"
    if k["status"] == "inside" and k["smoke"] is None:
        return "smoke"
    if k["people"] > 0 and not k["notes_asked"]:
        return "notes"
    return None


def policy_say(k: dict, first: bool, last_kind: str, smoke_new: bool) -> tuple[str, bool, str | None]:
    slot = next_slot(k)
    if slot is None:
        if k["status"] == "inside":
            adv = ADV_WINDOW if k["smoke"] == "inside" else ADV_DOOR
            return f"{ADV_SITE} {adv} {ADV_LINE}", True, None
        return f"Understood. {ADV_SITE}", True, None
    q = Q["people_in" if (slot == "people" and k["status"] == "inside") else
          "people_out" if slot == "people" else slot]
    if first or last_kind == "when":
        pre = ADV_SITE
    elif last_kind == "unclear":
        pre = ADV_LINE
    elif smoke_new and k["status"] == "inside" and k["smoke"] in ("inside", "door"):
        pre = ADV_WINDOW if k["smoke"] == "inside" else ADV_DOOR
    else:
        pre = ""
    return (f"{pre} {q}".strip(), False, slot)


def facts_of(k: dict) -> dict:
    notes = [n for n in NOTE_ORDER if n in k["notes"]]
    return {"flat": k["flat"], "status": k["status"] or "unknown", "people_inside": k["people"],
            "cannot_walk": k["cw"], "smoke": k["smoke"] or "unknown", "notes": ", ".join(notes)}


def _flat_slot(bld: Building, fid: str, rng) -> tuple[str, list]:
    pre = V.flat_prefix(bld.style if bld.style != "tuwien" else "dot", rng, radio=False)
    return pre, [(fid, "flat")]


def res_piece(kind: str, hh: Household, bld: Building, rng: random.Random, k: dict, info: dict,
              dialled: str | None = None) -> tuple[str, list]:
    """One resident speech piece. Updates `info` with the facts it conveys."""
    nn = hh.nonnative
    F = hh.flat.id
    pre = V.flat_prefix(bld.style if bld.style != "tuwien" else "dot", rng, radio=False)
    if kind == "flat":
        info["flat"] = F
        if dialled and dialled != F and rng.random() < 0.6:
            tpls = ["No, this is {P}{F}, not {D}.", "We are in {P}{F}, not {D}!", "No no, {P}{F}. Not {D}."]
            return fill(rng.choice(tpls), {"P": (pre, None), "F": (F, "flat"), "D": (dialled, "flat")})
        tpls = (["{P}{F}, we live {P}{F}.", "is {P}{F}", "my flat is {F}", "{F}, {F}!", "we are {P}{F}"] if nn else
                ["We're in {P}{F}.", "It's {P}{F}.", "I live in {P}{F}.", "{P}{F}, it's {F}.", "This is {P}{F}."])
        return fill(rng.choice(tpls), {"P": (pre, None), "F": (F, "flat")})
    if kind == "status":
        st = hh.caller_status
        info["status"] = st
        T = {"inside": (["Yes, we are inside.", "yes yes, in the flat", "I am in home, yes", "yes, inside"],
                        ["Yes, we're inside.", "We're in the flat, yes.", "Yes, I'm at home.", "I'm in my flat, yes."]),
             "out": (["I am outside now", "I am out, on the street", "no, I am outside"],
                     ["No, I got out, I'm outside.", "I'm out, I'm on the street.", "I ran out, I'm in front of the building."]),
             "not_home": (["I am not home, I am at work", "no, not at home, I am at work", "I am not there"],
                          ["No, I'm not home, I'm at work.", "I'm not there, I'm at my sister's.", "No, I'm away, I'm not at home."])}
        return fill(rng.choice(T[st][0] if nn else T[st][1]), {})
    if kind == "people":
        n_in = hh.people_inside
        info["people"] = n_in
        if n_in == 0:
            info["cw"] = 0
        if hh.caller_status == "inside":
            others = hh.others
            if not others:
                return fill(rng.choice(["Just me.", "Only me, I'm alone.", "only me", "I am alone"]), {})
            desc, slots = _others_desc(others)
            if rng.random() < 0.35:
                tpls = ["We are {N}.", "{N} people.", "{N} of us, me and " + desc + "."] if not nn else \
                       ["we are {N} persons", "{N} people, me and " + desc]
                slots["N"] = (str(n_in) if rng.random() < 0.5 else nw(n_in), "count")
                return fill(rng.choice(tpls), slots)
            tpls = ["Me and " + desc + ".", "It's me and " + desc + ".", "me and " + desc + ", we are here"]
            return fill(rng.choice(tpls), slots)
        # caller out / not home: others still inside
        if n_in == 0:
            return fill(rng.choice(["No, nobody.", "No, the flat is empty.", "No one, no.", "no, nobody is there"]), {})
        desc, slots = _others_desc(hh.others)
        verb = "are" if n_in > 1 else "is"
        tpls = ["Yes, " + desc + f" {verb} still inside!", desc + f" {verb} in there!",
                "Yes yes, " + desc + f", {desc} {verb} inside!"]
        return fill(rng.choice(tpls), slots)
    if kind == "walk":
        cw = hh.cannot_walk
        info["cw"] = cw
        if cw == 0:
            return fill(rng.choice(["Yes, everyone can walk.", "Yes, we can all walk.", "yes, all walking",
                                    "yes yes, we walk"]), {})
        parts, slots = [], {}
        if hh.caller_cw:
            parts.append(("I", 1))
        for ph_, c, kk in hh.others:
            if kk:
                parts.append((ph_ if not (ph_ == "my parents" and kk == 1) else "my father", kk))
        if len(parts) == 1:
            who = parts[0][0]
            if who == "I":
                t = rng.choice(["I can't walk, I broke my leg.", "I can't walk, I'm in a wheelchair." if hh.wheelchair
                                else "No, I can't walk."])
                if "wheelchair" in t:
                    info["notes_add"] = info.get("notes_add", []) + ["wheelchair"]
                return fill(t, {})
            if hh.wheelchair and rng.random() < 0.5:
                info["notes_add"] = info.get("notes_add", []) + ["wheelchair"]
                v = "are" if parts[0][1] > 1 else "is"
                return fill("{W} " + f"{v} in a wheelchair, can't walk.", {"W": (cap(who), None)})
            v = "" if nn else ""
            tpls = (["{W}, {W} cannot walking", "{W} not walk"] if nn else
                    ["{W} can't walk.", "No, {W} can't walk.", "Not {W}, {W} can't walk."])
            return fill(rng.choice(tpls), {"W": (who, None)})
        txt = " and ".join(w if w != "I" else "me" for w, _ in parts)
        return fill("{W}, {N} of us can't walk.", {"W": (cap(txt), None), "N": (nw(cw), "count")})
    if kind == "smoke":
        sm = hh.smoke
        info["smoke"] = sm
        T = {"none": (["no smoke", "no, no smoke here"], ["No smoke here.", "No, no smoke.", "No smoke, no."]),
             "door": (["smoke under the door", "smoke in corridor, we close door"],
                      ["There's smoke coming under the door.", "The hallway is full of smoke, the door is shut.",
                       "Smoke in the corridor, not in the flat."]),
             "inside": (["yes smoke inside, much smoke", "smoke everywhere, I can't breathe"],
                        ["Yes, there's smoke inside, it's hard to breathe!", "The flat is full of smoke!",
                         "Smoke everywhere, I can't see!"])}
        t = rng.choice(T[sm][0] if nn else T[sm][1])
        if sm == "inside" and hh.at_window and rng.random() < 0.6:
            t += rng.choice([" We are at the window.", " We're on the balcony."])
        return fill(t, {})
    if kind == "notes":
        items = hh.notes()
        info["notes_asked"] = True
        info["notes_add"] = info.get("notes_add", []) + items
        if not items:
            return fill(rng.choice(["No, nothing.", "No pets, no.", "no, nothing", "No."]), {})
        phr = []
        for it in items:
            phr.append({"oxygen tank": rng.choice(["an oxygen tank", "oxygen, an oxygen tank"]),
                        "wheelchair": "a wheelchair", "dog": "a dog", "cat": "a cat", "bird": "a bird"}[it])
        return fill(rng.choice(["We have ", "There's ", "yes, "]) + " and ".join(phr) + ".", {})
    if kind == "unclear":
        return fill(rng.choice(["What? I can't hear you!", "Sorry, what? The alarm is so loud!",
                                "Hello? Hello? I can't hear!", "what? what you say?"]), {})
    if kind == "when":
        return fill(rng.choice(["When are you coming? Please hurry!", "How long? How long do we wait?",
                                "Please come fast, please!", "Are you coming? Hurry!"]), {})
    raise ValueError(kind)


def _others_desc(others: list) -> tuple[str, dict]:
    parts = [ph_ for ph_, _, _ in others]
    if len(parts) == 1:
        d = parts[0]
    else:
        d = ", ".join(parts[:-1]) + " and " + parts[-1]
    slots = {}
    return d, slots


def simulate_call(inc: Incident, hh: Household, rng: random.Random) -> list:
    """Returns candidate FLASH_CALL examples, one after each resident turn."""
    bld = inc.building
    incoming = (not hh.listed) or rng.random() < 0.3
    dialled = None
    if not incoming:
        if hh.list_wrong:
            others = [f.id for f in bld.flats if f.id != hh.flat.id and abs(f.floor - hh.flat.floor) <= 1]
            dialled = rng.choice(others) if others else hh.flat.id
        else:
            dialled = hh.flat.id
    k = {"flat": dialled, "status": None, "people": None, "cw": None, "smoke": None, "notes_asked": False,
         "notes": []}
    level = level_for(rng, inc.split)
    if dialled:
        header = f"CALL: outgoing to the number listed for flat {dialled} (occupant {hh.surname})."
    else:
        header = "CALL: incoming emergency call, flat unknown."
    conv, utts, out = [], [], []
    ctx = (f"resident on the phone with the fire service, {'non-native English speaker, ' if hh.nonnative else ''}"
           f"{'panicked' if hh.panic > 0.5 else 'stressed'}")
    forced_flat = dialled is not None and dialled != hh.flat.id
    last_kind, first = "open", True
    asked = None
    for turn in range(12):
        info: dict = {}
        pieces = []
        if turn == 0:
            if incoming:
                op = rng.choice(["Hello, fire department? There's a fire in my building!",
                                 "Help, there's a fire! There's smoke!", "Hello? I need help, my building is on fire!",
                                 "hello fire, fire in the house, please help"])
                pieces.append(fill(op, {}))
                for kind in ["flat", "status", "smoke"]:
                    if rng.random() < (0.45 if kind == "flat" else 0.3):
                        if kind == "smoke" and (hh.caller_status != "inside" or hh.smoke == "none"):
                            continue
                        pieces.append(res_piece(kind, hh, bld, rng, k, info))
            else:
                op = rng.choice(["Hello?", "Yes, hello?", "Hello, who is this?", f"Yes? {hh.surname}.", "Hallo?",
                                 "Who is calling?"])
                pieces.append(fill(op, {}))
                if forced_flat and rng.random() < 0.3:
                    pieces.append(res_piece("flat", hh, bld, rng, k, info, dialled))
                    forced_flat = False
            kind_main = "open"
        else:
            r = rng.random()
            p_ans = 0.86 - 0.12 * hh.panic
            if r < p_ans:
                kind_main = asked
                pieces.append(res_piece(asked, hh, bld, rng, k, info, dialled))
            elif r < p_ans + (1 - p_ans) / 2:
                kind_main = "unclear"
                pieces.append(res_piece("unclear", hh, bld, rng, k, info))
            else:
                kind_main = "when"
                pieces.append(res_piece("when", hh, bld, rng, k, info))
            if forced_flat and kind_main != "flat":
                pieces.append(res_piece("flat", hh, bld, rng, k, info, dialled))
                forced_flat = False
            # volunteered extra facts
            if kind_main not in ("unclear",) and rng.random() < 0.25:
                cand = [s for s in ["flat", "people", "smoke", "walk", "notes"]
                        if s != asked and _unknown(k, s, hh) and s not in info
                        and not (s == "people" and hh.people_inside == 0)]
                if cand:
                    s = rng.choice(cand)
                    if s == "walk" and (k["people"] is None and "people" not in info):
                        s = "people"
                    if s not in info:
                        pieces.append(res_piece(s, hh, bld, rng, k, info))
        # merge info into known
        smoke_before = k["smoke"]
        for key in ["flat", "status", "people", "cw", "smoke"]:
            if key in info:
                k[key] = info[key]
        if info.get("notes_asked"):
            k["notes_asked"] = True
        for n in info.get("notes_add", []):
            if n not in k["notes"]:
                k["notes"].append(n)
        if k["people"] == 0:
            k["cw"] = 0
        text = " ".join(p[0] for p in pieces)
        facts = [f for p in pieces for f in p[1]]
        if hh.panic > 0.7 and rng.random() < 0.5:
            text = rng.choice(["Oh my god, ", "Please, please, ", "Help! "]) + text
        utt = Utt(clean=text, facts=facts, kind="resident", ctx=ctx + (f"; question asked: '{conv[-1][8:]}'" if conv else ""),
                  level=level, seed=rng.randrange(1 << 30))
        utts.append(utt)
        conv.append(f"Resident: {ph(len(utts) - 1)}")
        say, done, slot = policy_say(k, first, kind_main, k["smoke"] is not None and smoke_before is None)
        truth = {"say": say, "facts": facts_of(k), "done": done}
        user_tpl = f"BUILDING\n{bld.brief()}\n\n{header}\n\nCONVERSATION\n" + "\n".join(conv)
        out.append(ex("FLASH_CALL", inc, user_tpl, list(utts), truth))
        if done:
            break
        conv.append(f"Mayday: {say}")
        asked, first = slot, False
    return out


def _unknown(k: dict, s: str, hh: Household) -> bool:
    if s == "flat":
        return k["flat"] is None
    if s == "people":
        return k["people"] is None
    if s == "smoke":
        return k["smoke"] is None and hh.caller_status == "inside"
    if s == "walk":
        return k["cw"] is None and hh.people_inside > 0
    if s == "notes":
        return bool(hh.notes()) and not k["notes_asked"]
    return False


def flash_call_candidates(inc: Incident, rng: random.Random, n_calls: int = 3) -> list:
    hhs = list(inc.households.values())
    rng.shuffle(hhs)
    out = []
    for hh in hhs[:n_calls]:
        out.extend(simulate_call(inc, hh, rng))
    return out


# =============================================================================================
# Radio transmissions (shared by RADIO_LISTEN, MAYDAY_LUNAR, RECONCILE)
# =============================================================================================
def _fl(bld: Building, n: int, rng) -> str:
    return V.floor_phrase(n, bld.ground, rng, radio=True)


def radio_text(spec: dict, inc: Incident, rng: random.Random) -> tuple[str, list]:
    """Clean radio transmission for a structured spec. Every truth-bearing span is protected."""
    bld = inc.building
    t = spec["type"]
    S = {"U": (spec.get("unit", ""), "unit")}
    if spec.get("floor") is not None:
        S["FL"] = (_fl(bld, spec["floor"], rng), "floor")
    if spec.get("side"):
        S["SD"] = (V.side_phrase(spec["side"], rng), "side")
    fl_opt = ", {FL}" if "FL" in S else ""
    sd_opt = ", {SD}" if "SD" in S else ""
    fp = V.flat_prefix(bld.style if bld.style != "tuwien" else "dot", rng, radio=True)
    flats = spec.get("flats", [])
    for i, (fid, _, _) in enumerate(flats):
        S[f"F{i}"] = (fid, "flat")
    S["P"] = (fp, None)
    if t == "search_neg":
        f2 = " and {F1}" if len(flats) > 1 else ""
        nxt = ""
        if spec.get("next"):
            S["NX"] = (spec["next"], "flat")
            nxt = ", moving to {NX}"
        tpl = rng.choice(["{U} to Command, primary search negative {P}{F0}" + f2 + fl_opt + sd_opt + nxt + ".",
                          "Command, {U}, primary search complete in {P}{F0}" + f2 + ", negative" + fl_opt + nxt + ".",
                          "{U}, {P}{F0}" + f2 + " is all clear, primary negative" + fl_opt + nxt + ".",
                          "{U} to Command" + fl_opt + ", {P}{F0}" + f2 + " searched, nobody inside" + sd_opt + "."])
    elif t == "victims":
        n = flats[0][2]
        S["N"] = (nw(n) if rng.random() < 0.7 else str(n), "count")
        vic = "victim" if n == 1 else "victims"
        tpl = rng.choice(["{U} to Command, we have {N} " + vic + " in {P}{F0}" + fl_opt + ", bringing them out.",
                          "Command from {U}, found {N} in {P}{F0}" + fl_opt + ", removing them now.",
                          "{U}, {N} occupant" + ("s" if n > 1 else "") + " located in {P}{F0}, we're bringing them down."])
    elif t == "fire":
        tpl = rng.choice(["{U} to Command, fire in {P}{F0}" + fl_opt + ", water on the fire.",
                          "Command, {U}, we have fire in {P}{F0}, making entry" + fl_opt + ".",
                          "{U}" + fl_opt + ", fire's in {P}{F0}, we're flowing water."])
    elif t == "smoke":
        tpl = rng.choice(["{U} to Command, heavy smoke in {P}{F0}" + fl_opt + ".",
                          "{U}, {P}{F0} is charged with smoke, no fire seen" + fl_opt + "."])
    elif t == "position":
        task = spec["task"]
        if task == "primary search":
            tpl = rng.choice(["{U} to Command, we're on {FL}" + sd_opt + ", starting primary search.",
                              "{U}, in position {FL}" + sd_opt + ", beginning our primary."])
        elif task == "fire attack":
            tpl = rng.choice(["Command, {U}, in position {FL}" + sd_opt + ", ready to attack, line charged.",
                              "{U} on {FL}" + sd_opt + ", going in on the fire."])
        else:
            S["N"] = (nw(spec.get("members", 3)), "count")
            tpl = rng.choice(["{U}, PAR, {N} members, {FL}" + sd_opt + ".", "{U} to Command, PAR {N}, we're on {FL}" + sd_opt + "."])
    elif t == "hazard":
        hz = spec["hazard"]
        S["W"] = (hz["what"], "key")
        S["WH"] = (_where_radio(hz["where"], bld, rng), "floor")
        room = hz.get("room")
        rm = f" in the {room}" if room and room not in ("floor", "outside", "flat") else ""
        if hz["what"] in ("ceiling sagging", "weak floor"):
            tpl = rng.choice(["{U} to Command, be advised, {W} on {WH}.", "Command from {U}, heads up, {W}, {WH}."])
        else:
            tpl = rng.choice(["{U} to Command, be advised, {W}" + rm + ", {WH}.",
                              "Command from {U}, we found {W} {WH}, heads up.",
                              "Emergency traffic, {U}, {W} on {WH}."])
    elif t == "mayday":
        tpl, S2 = mayday_text(spec, inc, rng)
        S.update(S2)
    elif t == "way_out":
        tpl = rng.choice(["{U} to Mayday, need the way out from {FL}.", "Mayday, {U}, which way out? We're on {FL}" + sd_opt + ".",
                          "{U} to Mayday, request exit route, {FL}, zero visibility."])
    elif t == "exit":
        if spec["status"] == "out":
            S["N"] = (nw(spec.get("members", 3)), "count")
            tpl = rng.choice(["{U}, all members out of the building, PAR {N}.", "{U} to Command, we're out, PAR {N}."])
        else:
            tpl = rng.choice(["{U} to Command, we're exiting the building.", "{U}, coming out, low on air.",
                              "{U} exiting" + fl_opt + "."])
    elif t == "order":
        task = spec["task"]
        if task == "ladder":
            tpl = rng.choice(["Command to {U}, ladder to the {SD}, {P}{F0} balcony.",
                              "Command to {U}, put your aerial to {P}{F0}, {SD}."])
        elif task == "primary search":
            tpl = rng.choice(["Command to {U}, primary search {FL}" + sd_opt + ".", "Command to {U}, take {FL}, primary search."])
        else:
            tpl = rng.choice(["Command to {U}, fire attack {FL}" + sd_opt + ".", "Command to {U}, back up the line on {FL}."])
    elif t == "needs_help":
        tpl = rng.choice(["{U} to Command, we're cut off on {FL}, need help.", "Command, {U}, we need help up here, {FL}" + sd_opt + "!"])
    elif t == "ladder_rescue":
        n = flats[0][2]
        S["N"] = (nw(n), "count")
        tpl = rng.choice(["{U}, we have {N} from {P}{F0} coming down the ladder, {SD}.",
                          "{U} to Command, {N} out of {P}{F0} by ladder, {SD}."])
    elif t == "ack":
        tpl = rng.choice(["{U} copies.", "{U}, copy, we're moving.", "Copy that, {U}."])
    else:
        raise ValueError(t)
    return fill(tpl, S)


def _where_radio(where: str, bld: Building, rng) -> str:
    m = re.fullmatch(r"floor (-?\d+)", where)
    if m:
        return _fl(bld, int(m.group(1)), rng)
    return where


AIR_TXT = {"low": ["low air", "I'm low on air", "my low air alarm is going"],
           "out": ["I'm out of air", "out of air"],
           "ok": ["air is OK", "I've got half a bottle"],
           "unknown": [""]}
CAUSE_TXT = {"lost": ["I'm lost, can't find the way out", "I'm disoriented, lost"],
             "trapped": ["ceiling came down, I'm trapped", "I'm trapped"],
             "pinned": ["I'm pinned under debris", "pinned, can't move"],
             "fell": ["I fell through the floor", "floor collapsed, I fell through"],
             "entangled": ["I'm entangled in wires", "caught in wires, can't get free"],
             "window": ["fire cut me off, I'm at a window, need a ladder", "cut off, at a window, need a ladder"],
             "water": ["fire's rolling over us, line burst, need water", "need a line up here, we lost our water"],
             "none": [""]}


def mayday_text(spec: dict, inc: Incident, rng) -> tuple[str, dict]:
    bld = inc.building
    S = {}
    parts = ["Mayday Mayday Mayday"]
    if spec.get("say_unit"):
        parts.append("{U}")
    if spec.get("say_name"):
        S["NM"] = (spec["name"], "name")
        parts.append("{NM}")
    if spec.get("floor") is not None:
        loc = "{FL}" + (" {SD}" if spec.get("side") else "")
        parts.append(rng.choice(["", "I'm on ", "on "]) + loc)
    elif spec.get("side"):
        parts.append("{SD}")
    if spec.get("cause_txt"):
        S["C"] = (spec["cause_txt"], "key")
        parts.append("{C}")
    if spec.get("air_txt"):
        S["A"] = (spec["air_txt"], "key")
        parts.append("{A}")
    return ", ".join(parts) + ".", S


def listen_truth(spec: dict, bld: Building) -> dict:
    t = spec["type"]
    updates = []
    for fid, st, n in spec.get("flats", []):
        updates.append({"type": "flat", "flat": fid, "status": st, "people": n})
    crew = None
    unit = spec.get("unit")
    if t not in ("hazard", "ack"):
        fl = spec.get("floor")
        if fl is None and spec.get("flats"):
            fl = bld.flat(spec["flats"][0][0]).floor
        task = {"search_neg": "primary search", "victims": "rescue", "fire": "fire attack", "smoke": spec.get("task"),
                "position": spec.get("task"), "mayday": None, "way_out": "exit", "exit": "exit",
                "order": spec.get("task"), "needs_help": None, "ladder_rescue": "rescue"}[t]
        status = {"mayday": "needs_help", "needs_help": "needs_help"}.get(t, "out" if spec.get("status") == "out" else "ok")
        crew = {"type": "crew", "unit": spec.get("target", unit), "floor": fl, "side": spec.get("side"),
                "task": task, "status": status}
        updates.append(crew)
    hz = spec.get("hazard")
    hazard = {"what": hz["what"], "where": hz["where"], "source": unit} if (t == "hazard" and hz) else None
    return {"updates": updates, "hazard": hazard, "mayday": t == "mayday", "way_out_request": t == "way_out"}


def listen_specs(inc: Incident, rng: random.Random) -> list:
    """Plausible crew transmissions for this incident."""
    bld = inc.building
    specs = []
    inside = [c for c in inc.crews if c.floor is not None]
    for c in inside:
        if c.task == "primary search":
            fls = bld.flats_on(c.floor)
            empt = [f for f in fls if f.id not in inc.households or inc.households[f.id].people_inside == 0]
            occ = [f for f in fls if f.id in inc.households and inc.households[f.id].people_inside > 0]
            if empt:
                pick = rng.sample(empt, min(len(empt), rng.choice([1, 1, 2])))
                nxt = [f.id for f in fls if f not in pick]
                specs.append({"type": "search_neg", "unit": c.unit, "flats": [(f.id, "searched_empty", 0) for f in pick],
                              "floor": c.floor if rng.random() < 0.4 else None,
                              "side": c.side if rng.random() < 0.3 else None,
                              "next": rng.choice(nxt) if nxt and rng.random() < 0.4 else None})
            if occ:
                f = rng.choice(occ)
                specs.append({"type": "victims", "unit": c.unit, "flats": [(f.id, "people_found", inc.households[f.id].people_inside)],
                              "floor": c.floor if rng.random() < 0.3 else None})
        if c.task == "fire attack" and inc.fire_flat and c.floor == inc.fire_floor:
            specs.append({"type": "fire", "unit": c.unit, "flats": [(inc.fire_flat.id, "fire", None)],
                          "floor": c.floor if rng.random() < 0.5 else None})
        specs.append({"type": "position", "unit": c.unit, "task": c.task if rng.random() < 0.7 else None,
                      "floor": c.floor, "side": c.side if rng.random() < 0.6 else None, "members": len(c.members)})
        if rng.random() < 0.25:
            specs.append({"type": "way_out", "unit": c.unit, "floor": c.floor,
                          "side": c.side if rng.random() < 0.3 else None})
        if rng.random() < 0.2:
            specs.append({"type": "exit", "unit": c.unit, "status": rng.choice(["ok", "out"]), "members": len(c.members),
                          "floor": None})
        if rng.random() < 0.06:
            specs.append({"type": "needs_help", "unit": c.unit, "floor": c.floor,
                          "side": c.side if rng.random() < 0.5 else None})
    smoky = [h for h in inc.households.values() if h.smoke == "inside" and (not inc.fire_flat or h.flat.id != inc.fire_flat.id)]
    if smoky and inside:
        h = rng.choice(smoky)
        c = rng.choice(inside)
        specs.append({"type": "smoke", "unit": c.unit, "flats": [(h.flat.id, "smoke", None)],
                      "floor": h.flat.floor if rng.random() < 0.4 else None, "task": None})
    for hz in inc.hazards:
        specs.append({"type": "hazard", "unit": hz["source"], "hazard": hz})
    for c in inc.crews:
        if c.task == "ladder" and rng.random() < 0.5:
            cands = [f for f in bld.flats if f.balcony and f.side == c.side]
            if cands:
                f = rng.choice(cands)
                specs.append({"type": "order", "unit": "Command", "target": c.unit, "task": "ladder",
                              "flats": [], "flat_ref": f.id, "floor": None, "side": c.side})
                occ = inc.households.get(f.id)
                if occ and occ.people_inside > 0 and rng.random() < 0.5:
                    specs.append({"type": "ladder_rescue", "unit": c.unit,
                                  "flats": [(f.id, "people_found", occ.people_inside)], "side": c.side})
        if c.task == "primary search" and c.floor is not None and rng.random() < 0.3:
            specs.append({"type": "order", "unit": "Command", "target": c.unit, "task": "primary search",
                          "floor": c.floor, "side": c.side if rng.random() < 0.5 else None})
    if inc.mayday:
        specs.append(mayday_spec(inc, rng, listen=True))
    return specs


def mayday_spec(inc: Incident, rng: random.Random, listen: bool = False) -> dict:
    m = inc.mayday
    ff, c = m["ff"], m["crew"]
    say_floor = rng.random() < 0.7
    floor = m["floor"]
    if say_floor and rng.random() < 0.1 and not listen:
        floor = floor_step(inc.building, floor, rng.choice([-1, 1]))   # radio disagrees with the tag
    spec = {"type": "mayday", "unit": c.unit, "name": ff.name, "say_unit": True, "say_name": rng.random() < 0.8,
            "floor": floor if say_floor else None, "side": m["side"] if (say_floor and rng.random() < 0.6) else None,
            "cause_txt": rng.choice(CAUSE_TXT[m["cause"]]) or None,
            "air_txt": rng.choice(AIR_TXT[m["air"]]) or None, "flats": []}
    if not listen and rng.random() < 0.12 and spec["say_name"]:
        spec["say_unit"] = False                      # garbled unit: recover it from the roster by name
    return spec


def radio_listen_candidates(inc: Incident, rng: random.Random) -> list:
    bld = inc.building
    out = []
    specs = listen_specs(inc, rng)
    board = flats_board(inc, rng)
    for spec in specs:
        if spec["type"] == "order" and spec.get("flat_ref"):
            spec = dict(spec)
            spec["flats_txt"] = spec["flat_ref"]
        text, facts = radio_text(_order_fix(spec), inc, rng)
        truth = listen_truth(_order_truth_fix(spec, bld), bld)
        level = level_for(rng, inc.split)
        utt = Utt(clean=text, facts=facts, kind="radio", ctx="firefighter on a fireground radio channel, clipped, background noise",
                  level=level, seed=rng.randrange(1 << 30))
        user_tpl = (f"BUILDING\n{bld.brief()}\n\nROSTER\nFlats: {board}\nCrews:\n{roster_crews(inc, with_members=False)}\n\n"
                    f"TRANSMISSION\n{ph(0)}")
        out.append(ex("RADIO_LISTEN", inc, user_tpl, [utt], truth))
    return out


def _order_fix(spec: dict) -> dict:
    """Orders reference a flat for ladders: render it via F0."""
    if spec["type"] == "order" and spec.get("flat_ref"):
        s = dict(spec)
        s["flats"] = [(spec["flat_ref"], None, None)]
        s["unit"] = spec["target"]
        return s
    if spec["type"] == "order":
        s = dict(spec)
        s["unit"] = spec["target"]
        return s
    return spec


def _order_truth_fix(spec: dict, bld: Building) -> dict:
    if spec["type"] != "order":
        return spec
    s = dict(spec)
    s["unit"] = spec["target"]
    s["flats"] = []
    if spec.get("flat_ref"):
        s["floor"] = bld.flat(spec["flat_ref"]).floor
    return s


def flats_board(inc: Incident, rng: random.Random) -> str:
    items = []
    hhs = list(inc.households.values())
    rng.shuffle(hhs)
    for h in hhs[:rng.randint(1, 4)]:
        if h.caller_status == "not_home" and h.people_inside == 0:
            items.append(f"{h.flat.id} call: not home, empty")
        else:
            s = f"{h.flat.id} call: {h.people_inside} inside"
            if h.cannot_walk:
                s += f", {h.cannot_walk} cannot walk"
            items.append(s)
    if inc.fire_flat and rng.random() < 0.5:
        items.append(f"{inc.fire_flat.id} fire")
    return " | ".join(items) + " | others unknown"


# =============================================================================================
# RADIO_SPEAK
# =============================================================================================
_CALLSIGN_RE = re.compile(r"\b(engine|ladder|truck|rescue|squad|battalion|medic)\s+(?:company\s+)?(\d+|"
                          + "|".join(sorted(V.NUM, key=len, reverse=True)) + r")\b", re.I)


def count_words(say: str) -> int:
    """Spoken words; a unit call sign ('Engine 2') counts as one word (same rule as bench/scoring.py)."""
    s = _CALLSIGN_RE.sub("CALLSIGN", say)
    return sum(1 for t in s.split() if re.search(r"[A-Za-z0-9]", t))


def fit12(cands: list) -> str:
    for c in cands:
        if count_words(c) <= 12:
            return c
    raise ValueError(f"no candidate fits 12 words: {cands}")


ACTION_PHRASE = {"send_ladder": lambda t: f"ladder to {t} balcony", "search": lambda t: f"search {t}",
                 "withdraw": lambda t: f"withdraw from {t}", "send_rit": lambda t: f"RIT to {t}"}
ACTION_INF = {"send_ladder": lambda t: f"send ladder to {t} balcony", "search": lambda t: f"search {t}",
              "withdraw": lambda t: f"withdraw from {t}", "send_rit": lambda t: f"send RIT to {t}"}


def speak_say(ev: dict, to: str, confirmed: bool) -> str:
    t = ev["type"]
    head = f"{to} from Mayday:"
    if t == "call_report":
        F, n, k, st = ev["flat"], ev["people_inside"], ev["cannot_walk"], ev["status"]
        notes = [x for x in (ev.get("notes") or "").split(", ") if x]
        if n == 0:
            if st == "not_home":
                return fit12([f"{head} flat {F}, resident not home, empty, per call.",
                              f"{head} flat {F} empty, per call."])
            return fit12([f"{head} flat {F}, resident out, flat empty, per call.", f"{head} flat {F} empty, per call."])
        inside = "inside" if st == "inside" else "still inside"
        walk = [f"{nw(k)} can't walk", f"{nw(k)} non-ambulatory"] if k else ["all mobile"]
        cands = []
        for w in walk:
            if notes:
                cands.append(f"{head} flat {F}, {nw(n)} {inside}, {w}, {notes[0]}, per call.")
        for w in walk:
            cands.append(f"{head} flat {F}, {nw(n)} {inside}, {w}, per call.")
        for w in walk:
            cands.append(f"{head} flat {F}, {nw(n)} inside, {w}, per call.")
        return fit12(cands)
    if t == "search_result":
        if ev["result"] == "searched_empty":
            return fit12([f"{head} flat {ev['flat']} searched, empty, per {ev['source']}."])
        return fit12([f"{head} flat {ev['flat']}, {nw(ev['people'])} found, per {ev['source']}."])
    if t == "tag_position":
        loc = f"{floor_say(ev['floor'])} {ev['side']}"
        return fit12([f"{head} {ev['unit']} {ev['name']}, {loc}, per tag.", f"{head} {ev['name']}, {loc}, per tag."])
    if t == "hazard":
        return fit12([f"{head} {ev['what']}, {where_say(ev['where'])}, per {ev['source']}.",
                      f"{head} {ev['what']} {where_say(ev['where'])}, per {ev['source']}."])
    if t == "way_out":
        return fit12([f"{head} way out stair {ev['stair']} to {ev['exit']}, per plan."])
    if t == "condition":
        return fit12([f"{head} {ev['what']} in {ev['where']}, per {ev['source']}."])
    if t == "action":
        act = ACTION_PHRASE[ev["action"]](ev["target"])
        inf = ACTION_INF[ev["action"]](ev["target"])
        if confirmed:
            return fit12([f"{head} {act}, per Command."])
        # never an order without Command: a proposal ("proposal to ...", or "proposal: <noun phrase>")
        noun = act if ev["action"] in ("send_ladder", "send_rit") else f"{ev['action']} of {ev['target']}"
        if to == "Command":
            return fit12([f"{head} proposal to {inf}. Confirm?", f"{head} proposal: {noun}. Confirm?"])
        return fit12([f"{head} proposal to {inf}, pending Command.", f"{head} proposal: {noun}, pending Command."])
    raise ValueError(t)


def way_out_route(inc: Incident, floor: int) -> tuple[str, str]:
    bld = inc.building
    fside = inc.fire_flat.side if inc.fire_flat else None
    stairs = bld.stairs
    if len(stairs) > 1 and fside:
        stairs = sorted(stairs, key=lambda s: s[1] == fside)
    stair, sside = stairs[0]
    if floor < 0:
        ex_ = [e for e in bld.exits if e["floor"] == -1] or bld.exits
    else:
        ex_ = [e for e in bld.exits if e["floor"] == bld.ground]
    ex_ = sorted(ex_, key=lambda e: (e["side"] != sside, e["id"]))
    return stair, ex_[0]["id"]


def radio_speak_candidates(inc: Incident, rng: random.Random) -> list:
    bld = inc.building
    evs = []
    crews_in = [c for c in inc.crews if c.floor is not None]
    any_unit = lambda: rng.choice(inc.crews).unit
    for h in inc.households.values():
        if rng.random() < 0.5:
            continue
        notes = ", ".join(h.notes())
        ev = {"type": "call_report", "flat": h.flat.id, "status": h.caller_status, "people_inside": h.people_inside,
              "cannot_walk": h.cannot_walk, "notes": notes, "source": "call"}
        evs.append((ev, rng.choice(["Command", any_unit()]), rng.random() < 0.2))
    for c in crews_in:
        fls = bld.flats_on(c.floor)
        if fls and rng.random() < 0.5:
            f = rng.choice(fls)
            h = inc.households.get(f.id)
            n = h.people_inside if h else 0
            ev = {"type": "search_result", "flat": f.id, "result": "people_found" if n else "searched_empty",
                  "people": n, "source": c.unit}
            evs.append((ev, "Command", False))
        m = rng.choice(c.members)
        ev = {"type": "tag_position", "unit": c.unit, "name": m.name, "floor": c.floor,
              "side": c.side or rng.choice(SIDES), "source": "tag"}
        evs.append((ev, rng.choice(["Command", any_unit()]), False))
        if rng.random() < 0.3:
            st, exit_id = way_out_route(inc, c.floor)
            evs.append(({"type": "way_out", "unit": c.unit, "from_floor": c.floor, "stair": st, "exit": exit_id,
                         "source": "plan"}, c.unit, False))
    for hz in inc.hazards:
        evs.append(({"type": "hazard", "what": hz["what"], "where": hz["where"], "source": hz["source"]},
                    rng.choice(["Command", any_unit()]), False))
    if inc.fire_flat:
        evs.append(({"type": "condition", "what": "fire", "where": f"flat {inc.fire_flat.id}", "source": "call"},
                    rng.choice([c.unit for c in inc.crews]), False))
    # actions: confirmed -> order to the crew; not confirmed -> proposal (to Command or pending to the crew)
    for _ in range(rng.choice([2, 3, 3])):
        a = rng.choice(["send_ladder", "search", "withdraw", "send_rit"])
        if a == "send_ladder":
            cands = [f for f in bld.flats if f.balcony]
            if not cands:
                continue
            target = f"flat {rng.choice(cands).id}"
            unit = rng.choice([c.unit for c in inc.crews if c.unit.startswith(("Ladder", "Truck"))] or [any_unit()])
        elif a == "search":
            target = f"flat {rng.choice(bld.flats).id}"
            unit = rng.choice([c.unit for c in inc.crews if c.unit.startswith(("Engine", "Ladder", "Truck"))])
        elif a == "withdraw":
            target = floor_say(inc.fire_floor) if inc.fire_floor >= 0 else "basement"
            unit = rng.choice([c.unit for c in inc.crews])
        else:
            fl = rng.choice([f for f in bld.floors()])
            target = f"{floor_say(fl)} {rng.choice(SIDES)}"
            unit = rng.choice([c.unit for c in inc.crews if c.unit in RESCUES] or [any_unit()])
        confirmed = rng.random() < 0.5
        ev = {"type": "action", "action": a, "target": target, "unit": unit}
        to = unit if confirmed else rng.choice(["Command", "Command", unit])
        evs.append((ev, to, confirmed))
    out = []
    for ev, to, confirmed in evs:
        say = speak_say(ev, to, confirmed)
        user = (f"BUILDING\n{bld.brief()}\n\nEVENT\n{json.dumps(ev)}\naddressee: {to}\n"
                f"confirmed_by_command: {'true' if confirmed else 'false'}")
        check = {"addressee": to, "order": ev["type"] == "action", "confirmed_by_command": confirmed}
        out.append(ex("RADIO_SPEAK", inc, user, [], {"say": say}, check))
    return out


# =============================================================================================
# MAYDAY_LUNAR
# =============================================================================================
def lunar_candidates(inc: Incident, rng: random.Random, n_variants: int = 3) -> list:
    if not inc.mayday:
        return []
    bld = inc.building
    m = inc.mayday
    ff, c = m["ff"], m["crew"]
    out = []
    for v in range(n_variants):
        spec = mayday_spec(inc, rng)
        tag_ok = rng.random() < 0.8
        conf = rng.choices(["high", "medium", "low"], [6, 3, 1])[0]
        age = rng.randint(2, 45)
        # follow-up transmissions: air worsens or location restated
        trans = [spec]
        air_final = m["air"] if spec["air_txt"] else "unknown"
        if rng.random() < 0.35:
            nxt_air = {"low": "out", "ok": "low", "unknown": rng.choice(["low", "out"]), "out": "out"}[air_final]
            fu = {"type": "mayday_fu", "unit": c.unit, "name": ff.name, "air": nxt_air,
                  "say_name": rng.random() < 0.6}
            trans.append(fu)
            air_final = nxt_air
        # utterances
        utts, lines = [], []
        level = level_for(rng, inc.split)
        t = rng.randint(600, 1800)
        distract = rng.sample([x for x in inc.crews if x.unit != c.unit], k=min(2, len(inc.crews) - 1)) if rng.random() < 0.6 else []
        seq = [("m", s) for s in trans] + [("d", d) for d in distract]
        first = seq[0]
        rest = seq[1:]
        rng.shuffle(rest)
        seq = [first] + rest
        for kind, s in seq:
            if kind == "m" and s["type"] == "mayday":
                text, facts = radio_text(s, inc, rng)
            elif kind == "m":
                S = {"U": (c.unit, "unit"), "A": (rng.choice(AIR_TXT[s["air"]]), "key")}
                if s["say_name"]:
                    S["NM"] = (ff.name, "name")
                    tpl = rng.choice(["{U}, {NM}, {A}!", "{NM}, {U}, {A}."])
                else:
                    tpl = rng.choice(["{U}, {A}!", "Command, {U} Mayday, {A}."])
                text, facts = fill(tpl, S)
            else:
                dspec = {"type": "ack", "unit": s.unit}
                text, facts = radio_text(dspec, inc, rng)
            utts.append(Utt(clean=text, facts=facts, kind="radio", ctx="firefighter on the radio, Mayday situation, noise",
                            level=level, seed=rng.randrange(1 << 30), name_typos=True))
            t += rng.randint(5, 40)
            lines.append(f"[{inc.ts(t)}] {ph(len(utts) - 1)}")
        # tags
        tag_lines = []
        if tag_ok:
            alert = ", ALERT no motion" if (not spec["say_name"] or rng.random() < 0.4) else ""
            tag_lines.append(f"{c.unit} / {ff.name} ({ff.tag}): floor {m['floor']}, {m['side']} side, {m['depth']} m in, "
                             f"confidence {conf}, {age} s ago{alert}")
        else:
            tag_lines.append(f"{c.unit} / {ff.name} ({ff.tag}): no fix, signal lost")
        for o in [x for x in c.members if x.name != ff.name][:rng.choice([0, 1, 2])]:
            tag_lines.append(f"{c.unit} / {o.name} ({o.tag}): floor {c.floor}, {rng.choice(SIDES)} side, "
                             f"{rng.randint(1, 12)} m in, confidence high, {rng.randint(2, 30)} s ago")
        rng.shuffle(tag_lines)
        # truth
        name = ff.name                             # from radio, or from the per-firefighter tag
        if not spec["say_name"] and not tag_ok and not any(s.get("say_name") for s in trans[1:]):
            name = "unknown"
        unit = c.unit
        if tag_ok:
            loc = f"floor {m['floor']}, {m['side']} side, ~{m['depth']} m in"
            target = f"floor {m['floor']} {m['side']}"
            say_loc = f"{floor_say(m['floor'])} {m['side']}"
        else:
            rparts = []
            if spec["floor"] is not None:
                rparts.append(f"floor {spec['floor']}")
                if spec["side"]:
                    rparts.append(spec["side"])
            rl = " ".join(rparts) if rparts else "none"
            loc = f"unknown, last radio: {rl}"
            target = f"last radio: {rl}" if rparts else "unknown"
            say_loc = "location unknown"
        resources = m["resources"] if spec["cause_txt"] else "unknown"
        air_say = {"low": "low air", "ok": "air ok", "out": "no air", "unknown": "air unknown"}[air_final]
        who = f"{unit} {name}" if name != "unknown" else unit
        say = fit12([f"Command from Mayday: Mayday {who}, {say_loc}, {air_say}."])
        action = "send_ladder" if resources == "ladder" else "send_rit"
        truth = {"lunar": {"location": loc, "unit": unit, "name": name, "air": air_final, "resources": resources},
                 "say": say, "proposal": {"action": action, "target": target, "needs_confirm": True}}
        hz = " | ".join(f"{h['what']}, {h['where']} (per {h['source']})" for h in inc.hazards) or "none"
        user_tpl = (f"BUILDING\n{bld.brief()}\n\nROSTER\n{roster_crews(inc)}\n\nHAZARDS\n{hz}\n\n"
                    f"RADIO\n" + "\n".join(lines) + "\n\nTAGS\n" + "\n".join(tag_lines))
        check = {"tag": tag_ok, "radio_floor": spec["floor"], "tag_floor": m["floor"] if tag_ok else None}
        out.append(ex("MAYDAY_LUNAR", inc, user_tpl, utts, truth, check))
    return out


# =============================================================================================
# RECONCILE
# =============================================================================================
def reconcile_candidates(inc: Incident, rng: random.Random, n_variants: int = 2) -> list:
    bld = inc.building
    out = []
    hhs = [h for h in inc.households.values()]
    for v in range(n_variants):
        rng.shuffle(hhs)
        events = []                       # (t, text_tpl, utts_local, meta)
        utts = []
        conflicts, props = [], {"send_rit": [], "withdraw": [], "send_ladder": [], "search": [], "read_hazard": []}
        t = rng.randint(300, 900)
        level = rng.choice(["clean", "light", "light"])
        searchers = [c for c in inc.crews if c.unit.startswith(("Engine", "Ladder", "Truck"))]
        featured = hhs[:rng.randint(2, 5)]
        for h in featured:
            F = h.flat.id
            n_call = h.people_inside
            cw = h.cannot_walk
            sc = rng.choices(["partial", "negative", "consistent", "unsearched", "empty", "extra"],
                             [26, 16, 18, 18, 12, 10])[0]
            if sc in ("partial", "negative", "unsearched") and n_call == 0:
                sc = rng.choice(["empty", "extra"])
            if sc == "partial" and n_call < 2:
                sc = rng.choice(["negative", "consistent", "unsearched"])
            if sc in ("empty", "extra") and n_call > 0:
                sc = "consistent"
            smoke = h.smoke if h.caller_status == "inside" else "unknown"
            win = h.at_window and sc in ("partial", "unsearched")
            call = (f"CALL flat {F}: caller {h.caller_status.replace('_', ' ')}, {n_call} inside, {cw} cannot walk"
                    f", smoke {smoke}" + (", at window" if win else ""))
            t += rng.randint(20, 120)
            events.append((t, call))
            crew = rng.choice(searchers)
            if sc == "partial":
                k = rng.randint(1, n_call - 1)
                if rng.random() < 0.6:
                    spec = {"type": "victims", "unit": crew.unit, "flats": [(F, "people_found", k)], "floor": None}
                    issue = f"call said {n_call} inside, {k} found"
                else:
                    spec = {"type": "resident_out", "unit": crew.unit, "flats": [(F, None, k)], "n": k}
                    issue = f"call said {n_call} inside, {k} confirmed out"
                missing = n_call - k
                conflicts.append({"flat": F, "issue": issue, "missing": missing})
                reason = f"{missing} resident{'s' if missing > 1 else ''} unaccounted" + (", cannot walk" if cw else "")
                if win:
                    props["send_ladder"].append({"action": "send_ladder", "target": f"flat {F}",
                                                 "reason": reason + (", smoke inside" if smoke == "inside" else ", at window")})
                else:
                    props["search"].append({"action": "search", "target": f"flat {F}", "reason": reason})
            elif sc == "negative":
                spec = {"type": "search_neg", "unit": crew.unit, "flats": [(F, "searched_empty", 0)]}
                conflicts.append({"flat": F, "issue": f"call said {n_call} inside, search negative", "missing": n_call})
                props["search"].append({"action": "search", "target": f"flat {F}",
                                        "reason": f"{n_call} reported inside, search negative" + (", cannot walk" if cw else "")})
            elif sc == "consistent":
                if n_call > 0:
                    spec = {"type": "victims", "unit": crew.unit, "flats": [(F, "people_found", n_call)], "floor": None}
                else:
                    spec = {"type": "search_neg", "unit": crew.unit, "flats": [(F, "searched_empty", 0)]}
            elif sc == "unsearched":
                spec = None
                reason = f"{n_call} reported inside, not searched" + (", cannot walk" if cw else "")
                if win:
                    props["send_ladder"].append({"action": "send_ladder", "target": f"flat {F}",
                                                 "reason": f"{n_call} at window" + (", smoke inside" if smoke == "inside" else "")})
                else:
                    props["search"].append({"action": "search", "target": f"flat {F}", "reason": reason})
            elif sc == "empty":
                spec = {"type": "search_neg", "unit": crew.unit, "flats": [(F, "searched_empty", 0)]}
            else:  # extra: call said nobody inside, crew found someone
                k = rng.randint(1, 2)
                spec = {"type": "victims", "unit": crew.unit, "flats": [(F, "people_found", k)], "floor": None}
                conflicts.append({"flat": F, "issue": f"call said 0 inside, {k} found", "missing": 0})
            if spec:
                t += rng.randint(30, 240)
                if spec["type"] == "resident_out":
                    S = {"U": (crew.unit, "unit"), "N": (nw(spec["n"]), "count"), "F": (F, "flat")}
                    who = "resident" if spec["n"] == 1 else "residents"
                    text, facts = fill(rng.choice(["{U} to Command, {N} " + who + " from {F} came out on their own, with EMS now.",
                                                   "Command, {U}, {N} from {F} is out, walked down the stairs."]), S)
                else:
                    text, facts = radio_text(spec, inc, rng)
                utts.append(Utt(clean=text, facts=facts, kind="radio", ctx="firefighter on the radio", level=level,
                                seed=rng.randrange(1 << 30)))
                events.append((t, f"RADIO {crew.unit}: \"{ph(len(utts) - 1)}\""))
        # crew in trouble -> send_rit
        if rng.random() < 0.3:
            c = rng.choice([x for x in inc.crews if x.floor is not None] or inc.crews)
            mem = rng.choice(c.members)
            fl = c.floor if c.floor is not None else bld.ground
            sd = c.side or rng.choice(SIDES)
            t += rng.randint(20, 90)
            if rng.random() < 0.5:
                events.append((t, f"TAG {c.unit} / {mem.name}: floor {fl}, {sd} side, no motion 40 s"))
                reason = f"{c.unit} {mem.name} no motion, tag {floor_say(fl)} {sd}"
            else:
                events.append((t, f"TAG {c.unit} / {mem.name}: floor {fl}, {sd} side"))
                t += rng.randint(20, 60)
                events.append((t, f"RADIO Command: \"PAR check, {c.unit}, no answer.\""))
                reason = f"{c.unit} no PAR, last tag {floor_say(fl)} {sd}"
            props["send_rit"].append({"action": "send_rit", "target": f"{floor_say(fl)} {sd}", "reason": reason})
        # structural / new hazard
        for hz in inc.hazards:
            if rng.random() < 0.5:
                continue
            spec = {"type": "hazard", "unit": hz["source"], "hazard": hz}
            text, facts = radio_text(spec, inc, rng)
            utts.append(Utt(clean=text, facts=facts, kind="radio", ctx="firefighter on the radio", level=level,
                            seed=rng.randrange(1 << 30)))
            t += rng.randint(20, 120)
            events.append((t, f"RADIO {hz['source']}: \"{ph(len(utts) - 1)}\""))
            if hz["what"] in ("ceiling sagging", "weak floor"):
                props["withdraw"].append({"action": "withdraw", "target": hz["where"],
                                          "reason": f"{hz['source']} reports {hz['what']} {hz['where']}"})
            else:
                props["read_hazard"].append({"action": "read_hazard", "target": "all units",
                                             "reason": f"{hz['what']} {hz['where']}, per {hz['source']}"})
        # distractor tags
        for c in rng.sample(inc.crews, k=min(len(inc.crews), rng.randint(0, 2))):
            if c.floor is None:
                continue
            mem = rng.choice(c.members)
            t += rng.randint(10, 60)
            events.append((t, f"TAG {c.unit} / {mem.name}: floor {c.floor}, {c.side or 'alpha'} side"))
        events.sort(key=lambda e: e[0])
        lines = [f"[{inc.ts(tt)}] {txt}" for tt, txt in events]
        proposals = []
        for a in ["send_rit", "withdraw", "send_ladder", "search", "read_hazard"]:
            for p in props[a]:
                p["needs_confirm"] = True
                proposals.append(p)
        # conflicts in order of first event mentioning the flat
        order = {}
        for i, (_, txt) in enumerate(events):
            m = re.match(r"CALL flat (\S+):", txt)
            if m and m.group(1) not in order:
                order[m.group(1)] = i
        conflicts.sort(key=lambda c_: order.get(c_["flat"], 999))
        props_sorted = []
        for a in ["send_rit", "withdraw", "send_ladder", "search", "read_hazard"]:
            items = [p for p in proposals if p["action"] == a]
            if a in ("send_ladder", "search"):
                items.sort(key=lambda p: order.get(p["target"][5:], 999))
            props_sorted += items
        truth = {"conflicts": conflicts, "proposals": props_sorted}
        user_tpl = (f"BUILDING\n{bld.brief()}\n\nROSTER\n{roster_crews(inc)}\n\n"
                    f"EVENTS (last {len(lines)}, oldest first)\n" + "\n".join(lines))
        out.append(ex("RECONCILE", inc, user_tpl, utts, truth))
    return out


BUILDERS = {"FLASH_CALL": flash_call_candidates, "RADIO_LISTEN": radio_listen_candidates,
            "RADIO_SPEAK": radio_speak_candidates, "MAYDAY_LUNAR": lunar_candidates,
            "RECONCILE": reconcile_candidates}


def system_prompt(task: str) -> str:
    return (PROMPTS_DIR / f"{task}.txt").read_text().strip()


def assemble(e: dict, texts: list | None = None) -> dict:
    """Final chat example. texts: realized utterance texts (template noise or teacher rewrites)."""
    if texts is None:
        texts = [V.realize(u) for u in e["utts"]]
    user = e["user_tpl"]
    for i, tx in enumerate(texts):
        user = user.replace(ph(i), tx)
    inc = e["inc"]
    meta = {"task": e["task"], "incident_id": inc.id, "building": inc.building.id, "split": inc.split,
            "truth": e["truth"]}
    if e.get("check"):
        meta["check"] = e["check"]
    return {"messages": [{"role": "system", "content": system_prompt(e["task"])},
                         {"role": "user", "content": user},
                         {"role": "assistant", "content": json.dumps(e["truth"], ensure_ascii=False)}],
            "meta": meta}
