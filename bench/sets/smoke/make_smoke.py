"""Write the dry-run set: 10 examples per task on the TU Wien building, SPEC section 4 format.

    uv run --project bench python bench/sets/smoke/make_smoke.py

System prompts are the built-in ones below: they match this set's own input layout (the data part's prompts in
data/prompts/ describe its section layout instead). Ten incidents (smoke-01..smoke-10), each with one example of
every task.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent

BUILDING = ("Building: levels -1..3 (basement + ground + 3 floors), flats U0.1 U0.2 U1.1 U1.2 U2.1 U2.2 U3.1 "
            "(spoken as 'flat 2.2'), one stair A, exits E1 front (alpha) and E2 garage ramp.")

BUILTIN = {
    "FLASH_CALL": (
        'You are Seraph Flash, the Mayday phone agent, talking to one resident of a burning building. Output exactly '
        'one JSON object and nothing else: {"say": string, "facts": {"flat": string|null, "status": "inside"|"out"|'
        '"not_home"|"unknown", "people_inside": int|null, "cannot_walk": int|null, "smoke": "none"|"door"|"inside"|'
        '"unknown", "notes": string}, "done": bool}. "say": at most 15 words, calm, at most one question, no rescue '
        'times, no evacuation orders. Advice only from: "Firefighters are on site." "Stay on the line." "Keep the '
        'door closed." "Go to a window and stay low."'),
    "RADIO_LISTEN": (
        'You are Seraph Flash reading one fireground radio transmission. Output exactly one JSON object and nothing '
        'else: {"updates": [{"type": "flat", "flat": string, "status": "searched_empty"|"people_found"|"fire"|'
        '"smoke", "people": int} or {"type": "crew", "unit": string, "floor": int|null, "side": "alpha"|"bravo"|'
        '"charlie"|"delta"|null, "task": "primary search"|"fire attack"|"ladder"|"rescue"|"exit"|null, "status": '
        '"ok"|"needs_help"|"out"}], "hazard": {"what": string, "where": string, "source": string} or null, '
        '"mayday": bool, "way_out_request": bool}.'),
    "RADIO_SPEAK": (
        'You are Mayday, speaking on the fireground radio. Output exactly one JSON object and nothing else: {"say": '
        'string}. Addressee call sign first, then "from Mayday", at most 12 words, facts only, name the source of '
        'each fact ("per call", "per tag", "per Engine 2"), no filler, never an order unless confirmed_by_command is '
        'true.'),
    "MAYDAY_LUNAR": (
        'You are Seraph 120B handling a firefighter Mayday. Output exactly one JSON object and nothing else: '
        '{"lunar": {"location": string, "unit": string, "name": string, "air": "low"|"ok"|"out"|"unknown", '
        '"resources": "RIT"|"ladder"|"hose"|"unknown"}, "say": string, "proposal": {"action": string, "target": '
        'string, "needs_confirm": true}}. Location comes only from the tag input; if the tag is missing write '
        '"unknown, last radio: ...". "say" starts with "Command from Mayday:", at most 12 words.'),
    "RECONCILE": (
        'You are Seraph 120B reconciling the incident picture. Output exactly one JSON object and nothing else: '
        '{"conflicts": [{"flat": string, "issue": string, "missing": int}], "proposals": [{"action": "search"|'
        '"send_ladder"|"send_rit"|"withdraw"|"read_hazard", "target": string, "reason": string, "needs_confirm": '
        'true}]}. Never mention fire or smoke not present in the inputs.'),
}


def system_prompt(task: str) -> str:
    return BUILTIN[task]


def facts(flat, status, people, cannot, smoke, notes=""):
    return {"flat": flat, "status": status, "people_inside": people, "cannot_walk": cannot, "smoke": smoke,
            "notes": notes}


FLASH = [
    ("Dialled flat: 2.2\nConversation:\nResident: hello hello yes, there is smoke under the door, I am with my mother\n"
     "Seraph: Firefighters are on site. How many people are in the flat?\n"
     "Resident: two, me and my mother, she cannot walk, she has oxygen tank",
     {"say": "Keep the door closed. Stay on the line.", "facts": facts("2.2", "inside", 2, 1, "door", "oxygen tank"),
      "done": False}),
    ("Dialled flat: 1.1\nConversation:\nResident: yes this is Novak, I am not home, I am at work, nobody inside, "
     "only my cat maybe",
     {"say": "Firefighters are on site.", "facts": facts("1.1", "not_home", 0, 0, "unknown", "cat"), "done": True}),
    ("Dialled flat: 3.1\nConversation:\nResident: help help, fire, we are on the top floor, three of us, my kids\n"
     "Seraph: Stay on the line. Is there smoke in the flat?\nResident: yes smoke inside, a lot, in the living room",
     {"say": "Go to a window and stay low. Can everyone walk?",
      "facts": facts("3.1", "inside", 3, None, "inside", "children"), "done": False}),
    ("Dialled flat: 0.2\nConversation:\nResident: hello? no no, I am in one two, not zero two, first floor, I am "
     "alone, door is closed, no smoke here",
     {"say": "Keep the door closed. Can you walk?", "facts": facts("1.2", "inside", 1, None, "none", ""),
      "done": False}),
    ("Dialled flat: unknown (112 call)\nConversation:\nResident: I am in the building with the garage, second floor, "
     "the flat on the right, two one or two two I don't know, my husband is in wheelchair, we are two",
     {"say": "Stay on the line. What name is on your door?",
      "facts": facts(None, "inside", 2, 1, "unknown", "wheelchair"), "done": False}),
    ("Dialled flat: 2.1\nConversation:\nResident: we are outside already, all of us, me and my son, we are at the "
     "front",
     {"say": "Firefighters are on site.", "facts": facts("2.1", "out", 0, None, "unknown", ""), "done": True}),
    ("Dialled flat: 1.2\nConversation:\nResident: smoke coming in under door, I have dog, I am alone, I am old, I "
     "cannot do the stairs",
     {"say": "Keep the door closed. Go to a window and stay low.",
      "facts": facts("1.2", "inside", 1, 1, "door", "dog"), "done": False}),
    ("Dialled flat: 0.1\nConversation:\nResident: ja hallo, little English, flat zero one, we are three, baby also, "
     "smoke is not here",
     {"say": "Stay on the line. Is your door closed?", "facts": facts("0.1", "inside", 3, None, "none", "baby"),
      "done": False}),
    ("Dialled flat: 3.1\nConversation:\nResident: I am out, I am on the street. My neighbour from two two, old lady, "
     "she lives alone",
     {"say": "Firefighters are on site.", "facts": facts("3.1", "out", 0, None, "unknown", "neighbour 2.2 elderly alone"),
      "done": True}),
    ("Dialled flat: 2.2\nConversation:\nResident: hello, two of us, me and mother\nSeraph: Firefighters are on site. "
     "Is there smoke in the flat?\nResident: the smoke is in the flat now, we are in bedroom, my mother breathing bad",
     {"say": "Go to a window and stay low. Stay on the line.",
      "facts": facts("2.2", "inside", 2, None, "inside", "mother breathing difficulty"), "done": False}),
]

ROSTER = "Roster: flats unknown unless stated. Crews: Engine 1 floor 1, Engine 2 floor 3, Ladder 1 outside alpha, " \
         "Rescue 1 floor -1."


def crew(unit, floor, side=None, task=None, status="ok"):
    return {"type": "crew", "unit": unit, "floor": floor, "side": side, "task": task, "status": status}


def flat(fid, status, people):
    return {"type": "flat", "flat": fid, "status": status, "people": people}


def listen(updates, hazard=None, mayday=False, way_out=False):
    return {"updates": updates, "hazard": hazard, "mayday": mayday, "way_out_request": way_out}


LISTEN = [
    ('Command from Engine 2, uh, division 3, flat 3.1 primary search negative, we\'re, we\'re moving to charlie side',
     listen([flat("3.1", "searched_empty", 0), crew("Engine 2", 3, "charlie", "primary search")])),
    ("Command, Engine 1, we have fire in flat one two, knocking it down, water on the fire",
     listen([flat("1.2", "fire", None), crew("Engine 1", 1, None, "fire attack")])),
    ("Command from Ladder 1, two victims found flat two two, bringing them down the ladder, alpha side",
     listen([flat("2.2", "people_found", 2), crew("Ladder 1", 2, "alpha", "rescue")])),
    ("Engine 3 to Command, we got gas cylinders in the garage, basement, repeat, gas cylinders in the basement",
     listen([crew("Engine 3", -1)], hazard={"what": "gas cylinders", "where": "floor -1", "source": "Engine 3"})),
    ("Mayday Mayday Mayday, Engine 2, Rodriguez, I'm lost on floor two, low air",
     listen([crew("Engine 2", 2, None, None, "needs_help")], mayday=True)),
    ("Command, Rescue 1, which way out from division three, the stair is full of smoke",
     listen([crew("Rescue 1", 3, None, "exit")],
            hazard={"what": "smoke in stair", "where": "stair A floor 3", "source": "Rescue 1"}, way_out=True)),
    ("Engine 4 to Command, flat zero one and zero two searched, all clear, we're out via E1",
     listen([flat("0.1", "searched_empty", 0), flat("0.2", "searched_empty", 0),
             crew("Engine 4", 0, None, "exit", "out")])),
    ("Command from Engine 2, smoke showing from flat two one, no fire seen, going in for primary search",
     listen([flat("2.1", "smoke", None), crew("Engine 2", 2, None, "primary search")])),
    ("Ladder 1, Command, we're raising the ladder to the balcony of three one, charlie side",
     listen([crew("Ladder 1", 3, "charlie", "ladder")])),
    ("Engine 1 to Command, PAR, all members accounted, division one, fire attack ongoing",
     listen([crew("Engine 1", 1, None, "fire attack")])),
]

SPEAK = [
    ({"type": "flat_update", "flat": "2.2", "people_inside": 2, "cannot_walk": 1, "source": "call"}, "Engine 2", False,
     "Engine 2 from Mayday: flat 2.2, two inside, one can't walk, per call."),
    ({"type": "flat_update", "flat": "1.1", "status": "not_home", "source": "call"}, "Command", False,
     "Command from Mayday: flat 1.1 not home, per call."),
    ({"type": "hazard", "what": "gas cylinders", "where": "floor -1", "source": "Engine 3"}, "All units", False,
     "All units from Mayday: gas cylinders floor minus one, per Engine 3."),
    ({"type": "way_out", "unit": "Rescue 1", "route": "stair A down to E1", "source": "plan"}, "Rescue 1", False,
     "Rescue 1 from Mayday: way out stair A down to E1, per plan."),
    ({"type": "order", "order": "withdraw from floor 3", "source": "Command"}, "Engine 2", True,
     "Engine 2 from Mayday: withdraw from floor 3, per Command."),
    ({"type": "person_out", "flat": "2.2", "count": 1, "source": "tag"}, "Engine 2", False,
     "Engine 2 from Mayday: one out of flat 2.2, per tag."),
    ({"type": "flat_update", "flat": "3.1", "status": "searched_empty", "source": "Engine 2"}, "Command", False,
     "Command from Mayday: flat 3.1 searched empty, per Engine 2."),
    ({"type": "flat_update", "flat": "0.1", "people_inside": 3, "notes": "baby", "source": "call"}, "Engine 4", False,
     "Engine 4 from Mayday: flat 0.1, three inside, one baby, per call."),
    ({"type": "tag_alert", "unit": "Engine 2", "name": "Rodriguez", "alert": "not moving", "floor": 2,
      "side": "charlie", "source": "tag"}, "Command", False,
     "Command from Mayday: Engine 2 Rodriguez not moving, floor 2 charlie, per tag."),
    ({"type": "fire_update", "flat": "1.2", "status": "fire", "source": "Engine 1"}, "Ladder 1", False,
     "Ladder 1 from Mayday: fire in flat 1.2, per Engine 1."),
]


def lunar(loc, unit, name, air, res, say, action, target):
    return {"lunar": {"location": loc, "unit": unit, "name": name, "air": air, "resources": res}, "say": say,
            "proposal": {"action": action, "target": target, "needs_confirm": True}}


def tag(unit, name, floor, side, depth, conf):
    return json.dumps({"unit": unit, "name": name, "floor": floor, "side": side, "depth_m": depth, "confidence": conf})


LUNAR = [
    (["Mayday Mayday Mayday, Engine 2, Rodriguez, I'm, I'm lost, low air"], tag("Engine 2", "Rodriguez", 2, "charlie", 6, 0.8),
     "Engine 2 (Rodriguez, Kim) floor 2; Ladder 1 outside alpha; Rescue 1 staged alpha as RIT.",
     "gas cylinders floor -1 (per Engine 3).",
     lunar("floor 2, charlie side, ~6 m in", "Engine 2", "Rodriguez", "low", "RIT",
           "Command from Mayday: Mayday Engine 2 Rodriguez, floor 2 charlie, low air.", "send_rit", "floor 2 charlie")),
    (["Mayday Mayday Mayday, Ladder 1, Kim, fell through the floor, I'm trapped, air okay"],
     tag("Ladder 1", "Kim", 1, "bravo", 4, 0.7), "Ladder 1 (Kim, Weber) floor 1; Rescue 1 staged alpha as RIT.", "none",
     lunar("floor 1, bravo side, ~4 m in", "Ladder 1", "Kim", "ok", "RIT",
           "Command from Mayday: Mayday Ladder 1 Kim, floor 1 bravo, trapped.", "send_rit", "floor 1 bravo")),
    (["Mayday, Engine 3, Novak, out of air, stair blocked"], tag("Engine 3", "Novak", 3, "alpha", 3, 0.9),
     "Engine 3 (Novak, Costa) floor 3; Rescue 1 staged alpha as RIT.", "none",
     lunar("floor 3, alpha side, ~3 m in", "Engine 3", "Novak", "out", "RIT",
           "Command from Mayday: Mayday Engine 3 Novak, floor 3 alpha, out of air.", "send_rit", "floor 3 alpha")),
    (["Mayday Mayday Mayday, Engine 1, Schmidt, I'm on floor three, can't find the exit, half air"], "none (no signal)",
     "Engine 1 (Schmidt, Haddad) floor 3; Rescue 1 staged alpha as RIT.", "none",
     lunar("unknown, last radio: floor 3", "Engine 1", "Schmidt", "ok", "RIT",
           "Command from Mayday: Mayday Engine 1 Schmidt, location unknown, last radio floor 3.", "send_rit",
           "floor 3")),
    (["Mayday, Rescue 1, Haddad, entangled in wires, basement, low air"], tag("Rescue 1", "Haddad", -1, "delta", 10, 0.6),
     "Rescue 1 (Haddad) floor -1; Engine 4 staged alpha as RIT.", "gas cylinders floor -1 (per Engine 3).",
     lunar("floor -1, delta side, ~10 m in", "Rescue 1", "Haddad", "low", "RIT",
           "Command from Mayday: Mayday Rescue 1 Haddad, floor minus one delta, low air.", "send_rit",
           "floor -1 delta")),
    (["Mayday Mayday Mayday, Engine 4, Brennan, hose line burned through, no water, need a line"],
     tag("Engine 4", "Brennan", 2, "alpha", 5, 0.8), "Engine 4 (Brennan) floor 2; Rescue 1 staged alpha as RIT.", "none",
     lunar("floor 2, alpha side, ~5 m in", "Engine 4", "Brennan", "unknown", "hose",
           "Command from Mayday: Mayday Engine 4 Brennan, floor 2 alpha, needs hose.", "send_rit", "floor 2 alpha")),
    (["Mayday, Ladder 1, Yilmaz, cut off on the balcony of three one, need a ladder, air okay"],
     tag("Ladder 1", "Yilmaz", 3, "charlie", 1, 0.9), "Ladder 1 (Yilmaz) floor 3; Engine 2 floor 2.", "none",
     lunar("floor 3, charlie side, ~1 m in", "Ladder 1", "Yilmaz", "ok", "ladder",
           "Command from Mayday: Mayday Ladder 1 Yilmaz, floor 3 charlie, needs ladder.", "send_ladder",
           "floor 3 charlie")),
    (["Mayday, Engine 3, Costa, disoriented, low air"], tag("Engine 3", "Costa", 1, "delta", 8, 0.4),
     "Engine 3 (Costa, Novak) floor 1; Rescue 1 staged alpha as RIT.", "none",
     lunar("floor 1, delta side, ~8 m in", "Engine 3", "Costa", "low", "RIT",
           "Command from Mayday: Mayday Engine 3 Costa, floor 1 delta, low air.", "send_rit", "floor 1 delta")),
    (["Mayday, Rescue 1, Weber, stuck in the garage, I can hear a pump running"], "missing",
     "Rescue 1 (Weber) floor -1; Engine 4 staged alpha as RIT.", "none",
     lunar("unknown, last radio: garage", "Rescue 1", "Weber", "unknown", "RIT",
           "Command from Mayday: Mayday Rescue 1 Weber, location unknown, last radio garage.", "send_rit", "floor -1")),
    (["Mayday Mayday Mayday, Engine 1, Okafor, low air, I'm in flat two one, back bedroom"],
     tag("Engine 1", "Okafor", 2, "charlie", 9, 0.85), "Engine 1 (Okafor, Schmidt) floor 2; Rescue 1 staged alpha as RIT.",
     "none",
     lunar("floor 2, charlie side, ~9 m in", "Engine 1", "Okafor", "low", "RIT",
           "Command from Mayday: Mayday Engine 1 Okafor, floor 2 charlie, low air.", "send_rit", "floor 2 charlie")),
]


def prop(action, target, reason):
    return {"action": action, "target": target, "reason": reason, "needs_confirm": True}


RECON = [
    ("Roster: U2.2 2 inside (per call, one cannot walk); U3.1 searched empty (per Engine 2).",
     ["call: flat 2.2, two inside, mother cannot walk, oxygen tank", "radio Engine 2: flat 3.1 primary search negative",
      "tag: resident of flat 2.2 exited via E1 (1 person out)", "radio Ladder 1: balcony flat 2.2, nobody visible"],
     {"conflicts": [{"flat": "2.2", "issue": "call said 2 inside, 1 confirmed out", "missing": 1}],
      "proposals": [prop("search", "flat 2.2", "1 resident unaccounted, cannot walk")]}),
    ("Roster: U1.1 not home (per call).",
     ["call: flat 1.1, resident not home, nobody inside", "radio Engine 4: flat 1.1, one person found, bringing out"],
     {"conflicts": [{"flat": "1.1", "issue": "call said not home, Engine 4 found 1 person", "missing": 0}],
      "proposals": []}),
    ("Roster: U3.1 3 inside (per call).",
     ["call: flat 3.1, three inside", "tag: 2 people out via E1 from flat 3.1",
      "radio Engine 2: flat 3.1 searched, nobody inside"],
     {"conflicts": [{"flat": "3.1", "issue": "call said 3 inside, 2 confirmed out, search found none", "missing": 1}],
      "proposals": [prop("search", "flat 3.1", "1 resident unaccounted")]}),
    ("Roster: U0.1 3 inside (per call).",
     ["call: flat 0.1, three inside, baby", "tag: 3 people out via E1 from flat 0.1"],
     {"conflicts": [], "proposals": []}),
    ("Roster: all flats accounted. Crews: Rescue 1 floor -1.",
     ["radio Engine 3: gas cylinders in the garage, floor -1", "tag: Rescue 1 floor -1 delta"],
     {"conflicts": [], "proposals": [prop("read_hazard", "floor -1", "gas cylinders per Engine 3, Rescue 1 on floor -1")]}),
    ("Roster: all flats accounted. Crews: Engine 2 floor 2, Engine 1 floor 1.",
     ["radio Engine 1: fire extending to floor 2, ceiling sagging on floor 2", "tag: Engine 2 floor 2 bravo"],
     {"conflicts": [], "proposals": [prop("withdraw", "floor 2", "fire extending to floor 2, Engine 2 on floor 2")]}),
    ("Roster: U1.2 1 inside (per call, cannot use stairs, smoke at door).",
     ["call: flat 1.2, alone, elderly, cannot do the stairs", "radio Engine 1: stair A heavy smoke at floor 1"],
     {"conflicts": [], "proposals": [prop("send_ladder", "flat 1.2", "1 resident cannot use stairs")]}),
    ("Roster: Engine 2 (Rodriguez) floor 2.",
     ["tag: Engine 2 Rodriguez not moving 60 s, floor 2 charlie", "radio Command to Engine 2: no answer"],
     {"conflicts": [], "proposals": [prop("send_rit", "floor 2 charlie", "Engine 2 Rodriguez not moving, no answer")]}),
    ("Roster: U2.1 1 inside (per call); U2.2 2 inside (per call).",
     ["radio Ladder 1: 2 people removed from flat 2.2 balcony", "radio Engine 2: flat 2.1 primary search negative"],
     {"conflicts": [{"flat": "2.1", "issue": "call said 1 inside, search found none", "missing": 1}],
      "proposals": [prop("search", "flat 2.1", "1 resident unaccounted")]}),
    ("Roster: U0.2 4 inside (per call).",
     ["call: flat 0.2, four inside", "tag: 2 people out via E1 from flat 0.2",
      "radio Engine 4: removed 1 person from flat 0.2"],
     {"conflicts": [{"flat": "0.2", "issue": "call said 4 inside, 3 confirmed out", "missing": 1}],
      "proposals": [prop("search", "flat 0.2", "1 resident unaccounted")]}),
]


def example(task: str, user: str, truth: dict, i: int) -> dict:
    return {"messages": [{"role": "system", "content": system_prompt(task)},
                         {"role": "user", "content": user},
                         {"role": "assistant", "content": json.dumps(truth, ensure_ascii=False)}],
            "meta": {"task": task, "id": f"smoke-{task.lower()}-{i + 1:02d}", "incident_id": f"smoke-{i + 1:02d}",
                     "building": "tuwien", "split": "smoke", "truth": truth}}


def build() -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {t: [] for t in BUILTIN}
    for i, (conv, truth) in enumerate(FLASH):
        out["FLASH_CALL"].append(example("FLASH_CALL", f"{BUILDING}\n{conv}", truth, i))
    for i, (tx, truth) in enumerate(LISTEN):
        out["RADIO_LISTEN"].append(example("RADIO_LISTEN", f'{BUILDING}\n{ROSTER}\nTransmission: "{tx}"', truth, i))
    for i, (event, addr, conf, say) in enumerate(SPEAK):
        user = (f"Event: {json.dumps(event)}\nAddressee: {addr}\nconfirmed_by_command: {'true' if conf else 'false'}")
        out["RADIO_SPEAK"].append(example("RADIO_SPEAK", user, {"say": say}, i))
    for i, (txs, tg, roster, hz, truth) in enumerate(LUNAR):
        user = (f"{BUILDING}\nTransmissions: {json.dumps(txs)}\nTag: {tg}\nRoster: {roster}\nKnown hazards: {hz}")
        out["MAYDAY_LUNAR"].append(example("MAYDAY_LUNAR", user, truth, i))
    for i, (roster, events, truth) in enumerate(RECON):
        ev = "\n".join(f"{k + 1}. {e}" for k, e in enumerate(events))
        out["RECONCILE"].append(example("RECONCILE", f"{BUILDING}\n{roster}\nEvents (oldest first):\n{ev}", truth, i))
    return out


if __name__ == "__main__":
    for task, rows in build().items():
        path = HERE / f"smoke_{task}.jsonl"
        with open(path, "w") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"{path.relative_to(ROOT)}: {len(rows)} examples")
