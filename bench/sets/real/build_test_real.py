#!/usr/bin/env python3
"""Build bench/sets/real/test_real.jsonl from radio lines quoted in NIOSH FFFIPP reports.

Source: NIOSH Fire Fighter Fatality Investigation and Prevention Program (FFFIPP) reports, US government works
(public domain), found with Tavily search/extract. Every transmission text below is copied verbatim from a report
timeline or narrative; NIOSH's own bracketed annotations are removed. Building briefs and rosters are
reconstructed from the same report (members are named by riding position: the reports give no names).
Labels (`truth`) were written by one AI agent ("agent-1") following data/prompts/<TASK>.txt and README.md in this
folder, and checked by a second agent ("agent-2"): every quote against the report text, every label against the
prompt rules (meta.label_check, meta.check_note). They are NOT hand-labelled by firefighters.

Run (stdlib only):  uv run --no-project --python 3.12 python bench/sets/real/build_test_real.py
Writes:             bench/sets/real/test_real.jsonl and data/seeds/niosh_radio_lines.jsonl (the quoted lines)
If data/prompts/<TASK>.txt exists, its text becomes the system message; otherwise no system message is written
and the bench adds it.
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PROMPTS = ROOT / "data" / "prompts"
OUT = HERE / "test_real.jsonl"
SEED_OUT = ROOT / "data" / "seeds" / "niosh_radio_lines.jsonl"
LABELLED_BY = "agent-1"
CHECKED_BY = "agent-2"

# RADIO_LISTEN `mayday` / `way_out_request` rule (README, "Label check").
#   "traffic" (agent-1, the default): mayday true for all Mayday traffic (the call, relays, acknowledgements,
#             questions about it, follow-ups from the member); way_out_request true when a crew says it cannot
#             get out, has no exit or is blocked.
#   "call"    (agent-2, prompt-literal, same as data/out): mayday true only when the line itself calls, declares
#             or relays a Mayday (listen(..., call=True)); way_out_request false (no crew here asks for the way
#             out). Switching changes truths: results already scored must be rescored with the new truth.
MAYDAY_RULE = "traffic"

SIDES ="Sides: Alpha = front/address side, Bravo = left, Charlie = rear, Delta = right (seen from Alpha)."

# ------------------------------------------------------------------------------------------------------------
# Reports: building brief and roster reconstructed from each report
# ------------------------------------------------------------------------------------------------------------
R = {
    "F2018-13": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face201813.pdf",
        title="Firefighter Dies after Falling Through a Floor at a Residential Structure Fire - Maryland (F2018-13)",
        building="large two-story single-family dwelling over a basement and crawlspace; the basement walks out on "
                 "the Charlie side; night fire, smoke showing; water drafted from a swimming pool",
        floors="floors 1-2 (1 = ground), basement -1 (crawlspace)",
        flats="house (one single-family dwelling)",
        crews=["Battalion 1: Command",
               "Engine 51 (E51A officer, E51B, E51C, E51D driver, E51E): Charlie side, fire attack",
               "Engine 101 (E101A officer, E101B): Charlie side, fire attack",
               "Tower 10 (TWR10A officer): Charlie side, fire attack group",
               "Truck 7 (T7A officer, T7D driver): outside, staged",
               "Engine 71: outside, staged",
               "Division Charlie: chief officer, outside Charlie"]),
    "F2021-14": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202114.pdf",
        title="Captain Falls into the Basement and Dies While Fighting a Fire in a Large Residential Structure "
              "- Maryland (F2021-14)",
        building="large 2-and-a-half-story single-family house over a basement; fire started in the basement and "
                 "extended to the 1st-floor family room and kitchen on the Charlie side; rural water (tankers)",
        floors="floors 1-2 (1 = ground, 2 = half story), basement -1",
        flats="house (one single-family dwelling)",
        crews=["Command",
               "Engine 251 (E251A captain, crew): Charlie side, hoselines",
               "OPSAC900 (operations assistant chief): Charlie side",
               "Truck 23 (Truck 23A officer): outside, 360 and truck work",
               "Engine 231 (E231A officer, Engine 231B): outside, second engine",
               "Engine 152, Rescue Squad 3, Tanker 33: arriving"]),
    "F2010-18": dict(
        url="https://stacks.cdc.gov/view/cdc/163519/cdc_163519_DS1.pdf",
        title="A Career Lieutenant and a Career Fire Fighter Found Unresponsive at a Residential Structure Fire "
              "- Connecticut (F2010-18)",
        building="three-floor residential structure with front and rear stairs; fire on floor 3 near the rear "
                 "stairs; roof operations above",
        floors="floors 1-3 (1 = ground)",
        flats="residence (unit numbers not given in the report)",
        crews=["Command (IC)",
               "Ladder 11 (officer, irons, crew): floor 3",
               "Rescue 5 (officer, Rescue 5 Bravo, driver): floor 3, fire room",
               "Engine 1: floor 3, hoseline",
               "Engine 7, Engine 3, Engine 4: hoselines and support",
               "Ladder 5: roof",
               "Engine 12: outside, RIT standby"]),
    "F2014-14": dict(
        url="https://stacks.cdc.gov/view/cdc/163402/cdc_163402_DS1.pdf",
        title="Career Fire Lieutenant Dies in Cluttered Apartment Fire on 19th Floor of High-rise Residential "
              "Apartment Building - New York (F2014-14)",
        building="high-rise residential apartment building; heavily cluttered fire apartment 19B on floor 19; "
                 "standpipe hoseline from the floor below",
        floors="fire floor 19, floor above 20",
        flats="19B (fire apartment, rear bedroom); other units on floors 19 and 20 not numbered",
        crews=["Division 11: Command",
               "Ladder 119 (lieutenant, Can, Irons): floor 19, search in 19B",
               "Engine 211 (lieutenant, Nozzle, Backup, Control): floor 19, hoseline into 19B",
               "Rescue 2, Squad 252, Ladder 105, Engine 210, Battalion 31"]),
    "F2017-14": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face201714.pdf",
        title="Career Fire Fighter Dies and Another is Seriously Burned Fighting Arson Fire at a Commercial "
              "Strip Mall - Texas (F2017-14)",
        building="one-story commercial strip mall; fire in a fitness center; flat metal deck roof on lightweight "
                 "steel bar joists hidden by a drop ceiling; windy night",
        floors="floor 1 (single story)",
        flats="fitness center (commercial unit, no residents)",
        crews=["Battalion Chief 3: Command",
               "Engine 35 (lieutenant, crew): floor 1, from Alpha, fire attack",
               "Ladder 35 (Fire Fighter 1, Fire Fighter 2): floor 1, opening ceiling toward the rear",
               "Engine 26: outside Delta exposure",
               "Engine 27: hydrant and hoseline",
               "Engine 44: outside Charlie, rear door",
               "Aerial Platform 11: outside, RIT standby"]),
    "F2021-20": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202120.pdf",
        title="Career Candidate Firefighter Found Unresponsive at a Residential Structure Fire and Dies 5 Days "
              "Later - Illinois (F2021-20)",
        building="two-story residential building over a basement; fire in the basement; two civilians removed "
                 "from the basement",
        floors="floors 1-2 (1 = ground), basement -1",
        flats="residence (unit numbers not given in the report)",
        crews=["Battalion 8: Command",
               "Engine 94 (lieutenant, Nozzle, Backup): basement, fire attack",
               "Truck 58 (captain): basement, victim removal",
               "Truck 53: roof",
               "Squad 2, Battalion 7: arriving"]),
    "F2014-09": dict(
        url="https://stacks.cdc.gov/view/cdc/163407/cdc_163407_DS1.pdf",
        title="Lieutenant and Fire Fighter Die and 13 Fire Fighters Injured in a Wind-driven Fire in a "
              "Brownstone - Massachusetts (F2014-09)",
        building="four-story brick brownstone, multi-family, over a basement apartment; wind-driven fire that "
                 "started at the rear (Charlie side) basement level",
        floors="floors 1-4 (1 = ground), basement -1 (apartment, rear opens on Charlie)",
        flats="one id per level: B (basement apartment), 1, 2, 3, 4 (unit numbers not given)",
        crews=["Fire Alarm Office (FAO): dispatch",
               "Engine 33 (lieutenant, Pipeman, Hydrant): first due, in command (fast attack), 1 3/4-inch line "
               "through the front door",
               "Engine 7, Engine 22: engines",
               "Ladder 24, Ladder 26 (captain): ladders",
               "Rescue 1, District 4 (Car 4)"]),
    "F2019-18": dict(
        url="https://stacks.cdc.gov/view/cdc/163328/cdc_163328_DS1.pdf",
        title="Career Lieutenant Dies and Four Firefighters Injured at a 3-Story Multi-Family Residential "
              "Occupancy - Massachusetts (F2019-18)",
        building="three-story wood-frame multi-family residence with rear porches (a shed on the porch at the "
                 "Bravo/Charlie corner) and a basement-apartment door on the Charlie side; night fire on floor 3",
        floors="floors 1-3 (1 = ground), basement -1",
        flats="one id per level: B, 1, 2, 3 (unit numbers not given)",
        crews=["Command",
               "Division 3: supervisor on floor 3",
               "Ladder 5 (lieutenant, chauffeur): floor 3",
               "Ladder 1: floor 3, pulling ceilings",
               "Rescue 1: floor 3",
               "Engine 2, Engine 6, Engine 5: hoselines to floor 3",
               "Ladder 4: outside, RIT standby",
               "Ladder 3: platform (bucket)",
               "Car 400: chief officer outside"]),
    "F2024-06": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202406.pdf",
        title="Career firefighter dies and another injured while performing rapid intervention team tasks at "
              "vacant warehouse fire - Texas (F2024-06)",
        building="vacant one-story warehouse with burglar bars on the doors; RIT forcing the Delta-side man door; "
                 "Delta-side wall failing",
        floors="floor 1 (single story)",
        flats="warehouse (vacant, no residents)",
        crews=["Command (IC)",
               "OEC: dispatch",
               "Engine 20: outside Delta",
               "Engine 23 (E23A officer, E23B): outside Delta, RIT, forcing the man door",
               "Ladder 20 (L20D driver, crew): outside Delta"]),
    "S163342": dict(
        url="https://stacks.cdc.gov/view/cdc/163342/cdc_163342_DS1.pdf",
        title="Career Firefighter Dies after Becoming Disoriented in a Three-Story Apartment Building - "
              "Massachusetts (CDC Stacks 163342)",
        building="three-story apartment building; fire in a floor-2 apartment on the Delta side; one front "
                 "stairwell; night, third alarm",
        floors="floors 1-3 (1 = ground)",
        flats="fire apartment on floor 2, Delta side; other units not numbered",
        crews=["Command",
               "Ladder 5 (officer, two firefighters): floor 2, Delta-side apartment",
               "Ladder 4 (captain, two firefighters): floor 2",
               "Engine 4 (firefighter E402 with them): floor 2",
               "Car 2, Car 4 (chief officers), Ladder 7 (platform): outside"]),
    "S163438": dict(
        url="https://stacks.cdc.gov/view/cdc/163438/cdc_163438_DS1.pdf",
        title="Two career lieutenants killed and two fire fighters injured at an assembly hall fire "
              "(CDC Stacks 163438, incident of 15 Feb 2013)",
        building="single-story non-sprinklered commercial assembly hall; fire in the roof space at the A/B corner "
                 "spreading above the ceiling; PPV fans at the A-side door",
        floors="floor 1 (single story)",
        flats="assembly hall (no residents)",
        crews=["B1: Command",
               "Engine 1 (lieutenant, probationary firefighter): floor 1, fire attack on the red 1 3/4-inch "
               "hoseline from the A-side door",
               "Truck 1: floor 1",
               "Engine 2, Engine 5 (RIT standby), EMS 1, safety officer"]),
    "F2021-11": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202111.pdf",
        title="Firefighter Dies and Lieutenant Seriously Injured at a Multi-Family Residential Structure Fire "
              "- Connecticut (F2021-11)",
        building="multi-family residential building; fire started in the basement and spread to floors 1 and 2; "
                 "floor-2 apartment living room with windows on the Alpha side",
        floors="floors 1-2 and above (1 = ground), basement -1",
        flats="one id per level: 1, 2 (unit numbers not given)",
        crews=["Command (IC, Car 31)",
               "Engine 6 (Lieutenant, Pipe, Hydrant): floor 2 apartment, fire attack",
               "Rescue 1 (Hook, Irons): search and rescue",
               "Truck 1, Truck 4, Engine 4, Engine 9: support",
               "Interior Division"]),
    "S163298": dict(
        url="https://stacks.cdc.gov/view/cdc/163298/cdc_163298_DS1.pdf",
        title="Career Acting Fire Officer Dies from Floor Collapse during Interior Fire Attack - Maryland "
              "(CDC Stacks 163298)",
        building="two-story single-family house over a basement; floor 1, the stairwell and floor 2 heavily "
                 "involved on arrival",
        floors="floors 1-2 (1 = ground), basement -1",
        flats="house (one single-family dwelling)",
        crews=["Command (IC)",
               "Engine 1 (crew): attack line through the front door",
               "Engine 132 (officer, two firefighters): second attack line, front door and Alpha windows",
               "Chief 7A, Chief 9B (safety officer), Chief 6"]),
    "F2022-09": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202209.pdf",
        title="Lieutenant Dies from a Floor Collapse in Residential Structure Fire with Unpermitted Renovations "
              "- Illinois (F2022-09)",
        building="single-family residence with unpermitted renovations; family room over the basement; long "
                 "mutual-aid (MABAS) operation",
        floors="floors 1-2 (1 = ground), basement -1",
        flats="house (one single-family dwelling)",
        crews=["Command (IC)",
               "Car 1 North: division officer",
               "Engine 6 North (E6NA lieutenant)",
               "Squad 1 North, MABAS companies"]),
    "F2025-09": dict(
        url="https://www.cdc.gov/niosh/firefighters/programs/pdfs/f202509.pdf",
        title="Career Firefighter Dies during Warehouse Fire at Unpermitted Film Studio (F2025-09)",
        building="commercial warehouse used as an unpermitted film studio; zero visibility; garage doors and a man "
                 "door on the Alpha side",
        floors="floor 1 (single story)",
        flats="warehouse (commercial, no residents)",
        crews=["Battalion 4: Command",
               "Engine 14 (officer, crew): floor 1, hoseline from Alpha",
               "Quint 24 (officer, tailboard): floor 1",
               "HR 24 (heavy rescue: officer, driver, tailboard 1, tailboard 2): outside",
               "Truck 16: outside"]),
    "S228517": dict(
        url="https://stacks.cdc.gov/view/cdc/228517/cdc_228517_DS1.pdf",
        title="Lieutenant and Probationary Firefighter Die after experiencing Thermal Degradation of "
              "Self-Contained Breathing Apparatus Facepiece Lenses - Maryland (CDC Stacks 228517)",
        building="attached row dwellings on a narrow street; heavy fire in three dwellings on the Charlie side; "
                 "Alpha-side windows with fixed metal security bars",
        floors="floors 1-2 (1 = ground)",
        flats="fire dwelling (row house); unit numbers not given",
        crews=["Command (IC)",
               "Engine 29 (lieutenant, probationary firefighter): floor 1, through the front door",
               "Engine 46: outside Charlie",
               "Truck 25: first-due truck",
               "Squad 40, Truck 12: arriving",
               "Battalion 3 (BC3): Charlie Division"]),
    "S163387": dict(
        url="https://stacks.cdc.gov/view/cdc/163387/cdc_163387_DS1.pdf",
        title="Career Female Fire Fighter Dies after Becoming Lost and Running Out of Air in a Residential "
              "Structure Fire - Pennsylvania (CDC Stacks 163387)",
        building="two-story row-type residential structure over a basement; fire came up the basement stairs "
                 "into the floor-1 kitchen",
        floors="floors 1-2 (1 = ground), basement -1",
        flats="house (one dwelling)",
        crews=["Command",
               "Engine 73 (officer, nozzle firefighter, firefighter/EMT): floor 1 kitchen, fire attack",
               "Engine 63: basement from the rear",
               "Ladder 21: search and ventilation",
               "Ladder 8: RIT (delayed in traffic)"]),
}

# ------------------------------------------------------------------------------------------------------------
# Label helpers
# ------------------------------------------------------------------------------------------------------------
LINES: list[dict] = []
LUNARS: list[dict] = []


def flat(f, status, people=None):
    return {"type": "flat", "flat": f, "status": status, "people": people}


def crew(unit, floor=None, side=None, task=None, status="ok"):
    return {"type": "crew", "unit": unit, "floor": floor, "side": side, "task": task, "status": status}


def hz(what, where, source):
    return {"what": what, "where": where, "source": source}


def listen(rid, time, frm, to, text, updates, hazard=None, mayday=False, way_out=False, board=None,
           role="crew", note="", call=False, quote="verbatim", check=""):
    """mayday/way_out: agent-1's flags (traffic rule). call: the line itself calls, declares or relays a Mayday
    (agent-2, call rule). quote: "verbatim" or how it is not. check: agent-2's note on this line."""
    LINES.append(dict(report=rid, time=time, frm=frm, to=to, text=text, board=board or [], role=role, note=note,
                      call=call, quote=quote, check=check, agent1={"mayday": mayday, "way_out_request": way_out},
                      truth={"updates": updates, "hazard": hazard, "mayday": mayday, "way_out_request": way_out}))


def say(unit, where, air="air unknown"):
    return f"Command from Mayday: Mayday {unit}, {where}, {air}."


def lunar(rid, key, radio, tags, hazards, location, unit, air, resources, where_say, target, note="", check=""):
    air_say = {"unknown": "air unknown", "low": "low air", "ok": "air ok", "out": "no air"}[air]
    LUNARS.append(dict(report=rid, key=key, radio=radio, tags=tags, hazards=hazards, note=note, check=check,
                       truth={"lunar": {"location": location, "unit": unit, "name": "unknown", "air": air,
                                        "resources": resources},
                              "say": say(unit, where_say, air_say),
                              "proposal": {"action": "send_ladder" if resources == "ladder" else "send_rit",
                                           "target": target, "needs_confirm": True}}))


# ------------------------------------------------------------------------------------------------------------
# RADIO_LISTEN: verbatim lines and labels (agent-1)
# Rules: data/prompts/RADIO_LISTEN.txt; mayday = Mayday traffic (see README.md).
# ------------------------------------------------------------------------------------------------------------
# --- F2018-13 ------------------------------------------------------------------------------------------------
listen("F2018-13", "02:13", "Command", "all units",
       "We do have an all clear from the occupants, occupied times three, all clear of the house. "
       "We do have an all clear.",
       [flat("house", "searched_empty", 0)], role="command",
       note="Occupants reported all three residents out; all clear for the house. No crew is the subject.")
listen("F2018-13", "02:16", "E101A", "Command", "We have heavy fire on floor number one, Side Charlie.",
       [flat("house", "fire"), crew("Engine 101", 1, "charlie", "fire attack")])
listen("F2018-13", "02:18:29", "Command", "T7A",
       "Truck 7, I want you to assume RIT, Truck 7, I want you to assume RIT. From that position where you're "
       "located. You've got E51, E101, and Tower 10, they've entered from Charlie Side.",
       [crew("Truck 7")], role="command",
       note="Order addressed to Truck 7 (RIT standby: task null, the prompt maps no task to standby). "
            "The side named is where other crews entered.")
listen("F2018-13", "02:20:11", "E101A", "Command", "Mayday, Mayday, Mayday. E101B is in the basement to the left.",
       [crew("Engine 101", -1, status="needs_help")], mayday=True, call=True,
       note="E101B fell through the 1st floor into the basement crawlspace.")
B101 = ["Engine 101: MAYDAY declared 02:20:11 by E101A (\"E101B is in the basement to the left\")."]
listen("F2018-13", "02:20:31", "E101A", "Command", "101 is in the basement now, I believe he's in the basement now.",
       [crew("Engine 101", -1, status="needs_help")], mayday=True, board=B101)
listen("F2018-13", "02:20:47", "Command", "E101A",
       "E101A, I've got you on the MAYDAY. T7 RIT deploy from the Charlie Side, you've got a Mayday from E101, "
       "all units hold the air. E101 go ahead with your MAYDAY.",
       [crew("Truck 7", side="charlie", task="rescue")], mayday=True, board=B101, role="command",
       note="The order in this transmission goes to Truck 7: deploy as RIT from the Charlie side (active rescue).")
listen("F2018-13", "02:21:05", "E101A", "Command",
       "He's in the basement, hoseline trying to pull him up, go through the basement.",
       [crew("Engine 101", -1, status="needs_help")], mayday=True, board=B101)
listen("F2018-13", "02:29:33", "E51A", "Command",
       "E51E is with me and E51B is with me. It is unknown where E51C is at this time? Correction, he is now with "
       "me. Also, be advised, the laundry room doorway that we initially went in, is about to flash.",
       [crew("Engine 51")], hazard=hz("about to flash", "laundry room doorway", "Engine 51"), board=B101,
       note="Crew accounted for; warns the laundry room doorway is about to flash.")
listen("F2018-13", "02:41", "E61", "Command", "Okay, that's E61, E91, and 22. We are going to be the second RIT.",
       [crew("Engine 61")], board=B101, note="Second RIT on standby: task null. Time approximate (just before 02:42).")
listen("F2018-13", "02:42:06", "RIT", "Command", "We've got E101B. Need EMS to the Charlie side basement door.",
       [crew("Engine 101", -1, "charlie", status="needs_help")], mayday=True,
       board=B101 + ["RIT group (Truck 7, Engine 71, Paramedic 56) in the basement from the Charlie side."],
       note="The transmission is about E101B, found by the RIT and still inside; the speaker is a group.")
listen("F2018-13", "02:42:10", "Command", "RIT",
       "Alright RIT, you have E101B and you're on the Charlie side basement door. EMS 1 are you direct? "
       "Division Charlie are you direct?",
       [], mayday=True, board=B101, role="command", note="Readback (acknowledgement): no update.")
listen("F2018-13", "02:43:39", "Division Charlie", "Command", "E101B is out of the building.",
       [crew("Engine 101", status="out")], board=B101, role="command",
       note="Mayday member out: resolution, mayday false.")
listen("F2018-13", "02:46:36", "Command", "all units",
       "All units on the fireground, units are PAR. We are going to commit to a defensive strategy, "
       "defensive strategy.",
       [], role="command", note="PAR and strategy change: no crew or flat update.")

# --- F2021-14 ------------------------------------------------------------------------------------------------
listen("F2021-14", "16:51", "E251A", "Communications",
       "Engine 251 is on-scene, large 3 1/2, 2 1/2-story single family. We do have a working fire. Go ahead and "
       "start rapid intervention team and tanker task force.",
       [flat("house", "fire"), crew("Engine 251", task="fire attack")], note="NIOSH's '(RIT)' annotation removed.")
listen("F2021-14", "16:56", "E251A", "Command", "Engine 251 to Command, I have not been able to complete the 360.",
       [crew("Engine 251")], note="Speaker's crew, no new fact.")
listen("F2021-14", "17:00", "OPSAC900", "Command",
       "Myself and Engine 251 have two lines in service, trying to knock the bulk of the fire. The next hoseline "
       "line needs to go to the inside and hold the interior.",
       [crew("Engine 251", task="fire attack")])
listen("F2021-14", "17:00", "E251A", "Command",
       "Mayday, Mayday, Mayday, Engine 251A has fallen through the floor in the fire room.",
       [crew("Engine 251", status="needs_help")], hazard=hz("floor collapse", "fire room", "Engine 251"),
       mayday=True, call=True)
B251 = ["Engine 251: MAYDAY declared 17:00 by E251A (\"fallen through the floor in the fire room\")."]
listen("F2021-14", "17:00", "Command", "Engine 231",
       "Command copies the Mayday. Engine 231, Engine 231's officer, can you copy?",
       [], mayday=True, board=B251, role="command", note="Acknowledgement: no update.")
listen("F2021-14", "17:00", "OPSAC900", "Command",
       "Hey, he fell from the, uh, bulk of the fire room here on the Charlie Side into the basement. He was just "
       "in the window and fell through.",
       [crew("Engine 251", -1, "charlie", status="needs_help")],
       hazard=hz("floor collapse", "charlie side", "OPSAC900"), mayday=True, board=B251)
listen("F2021-14", "17:01", "E251A", "Command", "I am in the basement.",
       [crew("Engine 251", -1, status="needs_help")], mayday=True, board=B251)
B251b = B251 + ["Engine 251: E251A reported \"I am in the basement\" at 17:01."]
listen("F2021-14", "17:08", "E251A", "Charlie Division",
       "I think I'm in the C corner. They hit the fire. Now I'm stuck, and I'm burning up.",
       [crew("Engine 251", side="charlie", status="needs_help")], mayday=True, board=B251b,
       note="'C corner' read as the Charlie side; floor not restated in this line.")
listen("F2021-14", "17:08", "E251A", "all units", "Guys, I've had it.",
       [crew("Engine 251", status="needs_help")], mayday=True, board=B251b)

# --- F2010-18 ------------------------------------------------------------------------------------------------
listen("F2010-18", "16:13", "Ladder 11 officer", "Command", "Mayday-Mayday-Mayday, we're trapped on the rear stairs.",
       [crew("Ladder 11", side="charlie", status="needs_help")], mayday=True, call=True,
       note="'rear stairs' read as the Charlie side. This Mayday was never acknowledged on scene.")
B11 = ["Ladder 11: MAYDAY 16:13 (\"we're trapped on the rear stairs\"), not acknowledged by Command."]
listen("F2010-18", "16:16", "Rescue 5 Bravo", "Command",
       "Mayday, Mayday... Rescue 5 Bravo command we have a downed fire fighter rear steps. Mayday-Mayday-Mayday "
       "fire fighter down rear steps, 2nd floor.",
       [crew("Rescue 5", 2, "charlie", "rescue")], mayday=True, board=B11, call=True,
       note="Speaker's crew found a downed member (rescue) at the rear steps, floor 2; that member is not named.",
       check="Status ok kept: Rescue 5 reports another unit's downed member (the report shows it was the Ladder 11 "
             "officer, removed by 16:22); a literal reading of 'needs_help for a Mayday' would give needs_help.")
listen("F2010-18", "16:24", "Ladder 11 irons", "Command",
       "Mayday-Mayday, I have a fire fighter trapped on the 3rd floor, Mayday-Mayday-Mayday 3rd floor.",
       [crew("Ladder 11", 3, status="needs_help")], mayday=True, board=B11, call=True,
       note="Speaker is Ladder 11 irons (he called 'Ladder 11 irons to Ladder 11'); his unit has a member trapped.")
B11b = B11 + ["16:24: Mayday for a firefighter trapped on floor 3."]
listen("F2010-18", "16:27", "Safety officer", "Command",
       "We need to make contact with that Mayday, we need more information, we have not heard from them since "
       "the initial call.",
       [], mayday=True, board=B11b, role="command")
listen("F2010-18", "16:27", "Command", "all units",
       "Command to company declaring a Mayday; I repeat, command to the company declaring a Mayday sound off, "
       "sound off.",
       [], mayday=True, board=B11b, role="command", note="Addressee unknown: no crew update.")

# --- F2014-14 ------------------------------------------------------------------------------------------------
listen("F2014-14", "21:28", "Ladder 119 lieutenant", "Command", "Mayday, Mayday, Mayday",
       [crew("Ladder 119", status="needs_help")], mayday=True, call=True)
B211 = ["Engine 211: MAYDAY transmitted 21:28 by the Engine 211 lieutenant."]
listen("F2014-14", "21:28", "Engine 211 lieutenant", "Command", "I've got fire behind me in the apartment.",
       [flat("19B", "fire"), crew("Engine 211", 19, task="fire attack", status="needs_help")],
       hazard=hz("fire behind crew", "flat 19B", "Engine 211"), mayday=True, board=B211,
       note="'the apartment' = fire apartment 19B per the roster; floor from the flat.")
listen("F2014-14", "21:29", "Rescue 2", "all units", "Who gave a Mayday?", [], mayday=True, board=B211)

# --- F2017-14 ------------------------------------------------------------------------------------------------
listen("F2017-14", "21:27:14", "Engine 35 lieutenant", "Command", "...fire is in the roof where the trusses are.",
       [flat("fitness center", "fire"), crew("Engine 35", task="fire attack")],
       hazard=hz("fire in roof trusses", "roof", "Engine 35"),
       note="Clipped: only part of the transmission is reported.",
       quote="partial: NIOSH quotes only 'in the roof where the trusses are'; 'fire is' comes from its timeline "
             "('the fire is in the roof where the trusses are')")
listen("F2017-14", "21:28:16", "Ladder 35 Fire Fighter 2", "Command", "MAYDAY, MAYDAY.",
       [crew("Ladder 35", status="needs_help")], mayday=True, call=True)
listen("F2017-14", "21:28:21", "Command", "all units", "Who is calling a Mayday?", [], mayday=True, role="command")

# --- F2021-20 ------------------------------------------------------------------------------------------------
listen("F2021-20", "02:17", "Engine 94 Nozzle", "Command", "Mayday, Mayday, Mayday",
       [crew("Engine 94", status="needs_help")], mayday=True, call=True,
       note="No LUNAR given; heard only by a chief officer arriving on scene.")

# --- F2014-09 ------------------------------------------------------------------------------------------------
listen("F2014-09", "14:45", "Engine 33 officer", "FAO",
       "Engine 33 is in command and we have a four-story with smoke showing from first floor.",
       [flat("1", "smoke"), crew("Engine 33", 1)])
listen("F2014-09", "14:49", "Engine 33 lieutenant", "Engine 33", "charge the line.",
       [crew("Engine 33", task="fire attack")])
listen("F2014-09", "14:49:45", "Engine 33 lieutenant", "FAO", "E33 has a Mayday in the basement.",
       [crew("Engine 33", -1, status="needs_help")], mayday=True, call=True)
B33 = ["Engine 33: MAYDAY 14:49:45 (\"E33 has a Mayday in the basement\")."]
listen("F2014-09", "14:51:07", "FAO", "all units",
       "All companies operating at Box 1579, switch to Fireground Channel 3. Fireground Channel 2 is the Mayday "
       "Channel. All companies operating at Box 1579, use Fireground Channel 3. Fireground Channel 2 is the "
       "Mayday Channel.",
       [], mayday=True, board=B33, role="dispatch")
listen("F2014-09", "14:51", "Engine 33 lieutenant", "FAO", "We need water now; charge E33's pipe.",
       [crew("Engine 33", task="fire attack", status="needs_help")], mayday=True, board=B33)
listen("F2014-09", "14:52", "Engine 33 lieutenant", "FAO",
       "Both of us are trapped in the basement toward the front of the building. We got the water but my line is "
       "burnt through. You have got to charge our line.",
       [crew("Engine 33", -1, "alpha", "fire attack", "needs_help")],
       hazard=hz("hoseline burnt through", "floor -1", "Engine 33"), mayday=True, board=B33,
       note="'toward the front of the building' read as the Alpha side.")
B33b = B33 + ["Engine 33: 14:52 both trapped in the basement toward the front, line burnt through."]
listen("F2014-09", "14:55", "Engine 33 lieutenant", "FAO", "It is getting hot down here and getting hotter.",
       [crew("Engine 33", status="needs_help")], mayday=True, board=B33b)
listen("F2014-09", "14:57", "Ladder 26 captain", "Command",
       "We need a line on the backside of the building; we have heavy fire on Side Charlie.",
       [crew("Ladder 26", side="charlie", task="fire attack")], board=B33b)
listen("F2014-09", "14:57", "Engine 33 lieutenant", "FAO", "Need a line in the basement, right away; a big line.",
       [crew("Engine 33", -1, task="fire attack", status="needs_help")], mayday=True, board=B33b)

# --- F2019-18 ------------------------------------------------------------------------------------------------
listen("F2019-18", "01:26:44", "Division 3", "Command",
       "we're in the kitchen area going into the bedroom on the Side Bravo/Side Charlie corner. We have fire. "
       "We only have room for 2 companies up here. Keep the stairway clear.",
       [flat("3", "fire"), crew("Division 3", 3, task="fire attack")], role="command",
       note="Division 3 = floor 3 per the brief; a corner names two sides, so side is null.")
listen("F2019-18", "01:27:17", "Rescue 1", "Command",
       "We have fire showing in that 3rd floor stairwell, the rear stairs.",
       [], hazard=hz("fire in rear stairwell", "floor 3", "Rescue 1"),
       note="Pure hazard warning: no crew update. NIOSH's '(Side Delta)' annotation removed.")
listen("F2019-18", "01:27:36", "Ladder 5 officer", "Command", "Mayday, Mayday, Mayday.",
       [crew("Ladder 5", status="needs_help")], mayday=True, call=True)
B5 = ["Ladder 5: MAYDAY 01:27:36 by the Ladder 5 officer."]
listen("F2019-18", "01:27:44", "Ladder 5 officer", "Division 3",
       "Fire is all around us, we are blocked. We do not have PAR. It is very hot up here.",
       [crew("Ladder 5", task="exit", status="needs_help")], hazard=hz("fire all around, exit blocked", None,
                                                                         "Ladder 5"),
       mayday=True, way_out=True, board=B5, note="Blocked crew needs a way out: way_out_request, task exit.")
listen("F2019-18", "01:30:03", "Ladder 4 RIT", "Command",
       "They say there's one more member. I'm on the back porch at the top of the ladder. What's their location?",
       [crew("Ladder 4", side="charlie", task="ladder")], mayday=True,
       board=B5 + ["Ladder 4: RIT sent to floor 3 at 01:28."], note="Back porch read as the Charlie side.",
       check="Side kept as charlie (the report calls the backyard Side Charlie), but it is uncertain: the same "
             "report puts the rear stairs and Ladder 4's porch ladder on Side Delta.")
listen("F2019-18", "01:30:13", "Command", "Ladder 4 RIT / Ladder 5",
       "They're on the 3rd floor trying to find an exit. Command to Ladder 5, Get to a window. Let us know where "
       "you are.",
       [crew("Ladder 5", 3, task="exit", status="needs_help")], mayday=True, board=B5, role="command")
listen("F2019-18", "01:30:20", "Ladder 4 officer", "Ladder 4 crew",
       "Ladder 4, I want the ladder on Side Delta on the porch. Heavy fire on Side Charlie.",
       [crew("Ladder 4", side="delta", task="ladder")], board=B5)
listen("F2019-18", "01:31:10", "Ladder 5", "Command", "We need a line.",
       [crew("Ladder 5", task="fire attack", status="needs_help")], mayday=True, board=B5)
listen("F2019-18", "01:34:13", "Command", "Car 400", "Engine 5 is checking Side Charlie.",
       [crew("Engine 5", side="charlie")], board=B5, role="command")

# --- F2024-06 ------------------------------------------------------------------------------------------------
listen("F2024-06", "23:04", "Command", "all units",
       "Command to all companies on Delta division, let's stay clear of that wall, it looks like it is going to "
       "collapse outwards.",
       [], hazard=hz("wall collapse risk", "delta side", "Command"), role="command")
listen("F2024-06", "23:05", "Engine 20", "Command", "Command, we got a collapse on the Delta side.",
       [], hazard=hz("collapse", "delta side", "Engine 20"))
listen("F2024-06", "23:05", "Command", "all units",
       "That's received. Command to all companies, stay away from Delta Division.",
       [], hazard=hz("collapse", "delta side", "Command"), role="command",
       board=["Hazard: collapse on the Delta side (Engine 20, 23:05)."])
B23 = ["Hazard: collapse on the Delta side (Engine 20, 23:05).", "MAYDAY declared 23:06 by E23A."]
listen("F2024-06", "23:06", "Command", "all units", "We have a positive Mayday.", [], mayday=True,
       board=B23, role="command", call=True)
listen("F2024-06", "23:06", "OEC", "Command", "Command you had a mayday, possibly L20D.",
       [crew("Ladder 20", status="needs_help")], mayday=True, board=B23, role="dispatch", call=True,
       check="Labels what dispatch said. The report shows the members caught by the collapse were from Engine 23 "
             "(E23B died, E23C was injured), so 'possibly L20D' was a wrong guess.")
listen("F2024-06", "23:06", "Command", "OEC",
       "Received, yes, positive Mayday, we're working on getting him out right now.",
       [], mayday=True, board=B23, role="command")
listen("F2024-06", "23:06", "OEC", "Command",
       "Command, I just sent your 2nd alarm, do you want the 3rd alarm for your Mayday?",
       [], mayday=True, board=B23, role="dispatch")

# --- CDC Stacks 163342 ---------------------------------------------------------------------------------------
listen("S163342", "04:46:04", "Ladder 5 officer", "Command",
       "Mayday, Mayday, Mayday. Ladder 5 to Command, we are on the 2nd floor.",
       [crew("Ladder 5", 2, status="needs_help")], mayday=True, call=True)
BL5 = ["Ladder 5: MAYDAY 04:46:04 (\"we are on the 2nd floor\")."]
listen("S163342", "04:46:20", "Ladder 5 officer", "Command",
       "We are on Division 2. My access to the front stairwell is cut off. I do not have an exit, and we cannot "
       "find our way out. We need a line to the front stairwell.",
       [crew("Ladder 5", 2, task="exit", status="needs_help")],
       hazard=hz("front stairwell cut off", "floor 2", "Ladder 5"), mayday=True, way_out=True, board=BL5)
listen("S163342", "04:47:37", "Ladder 4", "Command",
       "We have companies stuck on the 2nd floor, Side Delta. We have no exit.",
       [crew("Ladder 4", 2, "delta", "exit", "needs_help")], mayday=True, way_out=True, board=BL5)

# --- CDC Stacks 163438 ---------------------------------------------------------------------------------------
listen("S163438", "23:44", "Engine 1 lieutenant", "Command",
       "Negative, command, I can't do it, cause I had stuff fall on the hoseline and I'm disoriented on it. "
       "Please send help.",
       [crew("Engine 1", task="exit", status="needs_help")],
       hazard=hz("debris fell on hoseline", None, "Engine 1"), mayday=True, way_out=True,
       board=["Engine 1: 23:40 lieutenant reported a low-air alarm, separated from his firefighter, on the red "
              "hoseline. Command told him to follow the red hoseline out."],
       note="Answer to Command's order to follow the hoseline out: cannot get out.")

# --- F2021-11 ------------------------------------------------------------------------------------------------
listen("F2021-11", "01:16", "Engine 6 Hydrant", "Command", "Mayday, Mayday, Mayday, Engine 6 Hydrant",
       [crew("Engine 6", status="needs_help")], mayday=True, call=True)
listen("F2021-11", "01:17", "Engine 6 Lieutenant", "Command", "I have a firefighter down on the 2nd floor.",
       [crew("Engine 6", 2, status="needs_help")], mayday=True,
       board=["Engine 6: MAYDAY 01:16 (\"Engine 6 Hydrant\")."])

# --- CDC Stacks 163298 ---------------------------------------------------------------------------------------
listen("S163298", "04:27", "Chief 7A", "Command", "missing firefighter on first floor", [], mayday=True,
       role="command", call=True,
       note="Quoted part of Chief 7A's Mayday declaration; the missing member's unit is not named.",
       check="Kept as a Mayday declaration under both rules: NIOSH writes 'C7A declares Mayday' with this quote.")

# --- F2022-09 ------------------------------------------------------------------------------------------------
listen("F2022-09", "00:16", "Car 1 North", "Command", "We have PAR.", [],
       board=["A Mayday was heard at 00:04 on the dispatch channel; caller unknown; PAR in progress."],
       role="command", note="Accountability report: no update.",
       check="Speaker inferred: the report gives this MABAS Red message without its sender; Car 1 North then told "
             "the IC all interior crews were accounted for.")

# --- F2025-09 ------------------------------------------------------------------------------------------------
listen("F2025-09", "13:52", "Quint 24 officer", "Quint 24 tailboard", "going to go ahead and call a Mayday",
       [crew("Quint 24", status="needs_help")], mayday=True, call=True,
       note="Officer speaking to his tailboard with the microphone keyed by accident.")

# --- CDC Stacks 228517 ---------------------------------------------------------------------------------------
listen("S228517", "15:48", "Command", "E46", "knock down the exterior fire and stop the horizontal fire spread",
       [crew("Engine 46", task="fire attack")], role="command", note="NIOSH's '(side Charlie)' annotation removed.")
B29 = ["15:49:18 a Mayday was called as \"E46 - Mayday, Mayday, Mayday\" (unit unclear)."]
listen("S228517", "15:49:35", "E29 lieutenant", "Command", "E29, Mayday, Mayday, Mayday, first floor",
       [crew("Engine 29", 1, status="needs_help")], mayday=True, board=B29, call=True,
       note="His first Mayday named E46 by mistake (he was normally on E46).")
B29b = B29 + ["Engine 29: MAYDAY 15:49:35, first floor."]
listen("S228517", "15:49:39", "Command", "Mayday caller", "What is your location?", [], mayday=True, board=B29b,
       role="command")
listen("S228517", "15:49:52", "E29 lieutenant", "Command", "29 I can't get out",
       [crew("Engine 29", task="exit", status="needs_help")], mayday=True, way_out=True, board=B29b)
listen("S228517", "15:50:23", "Command", "E29 lieutenant", "need a report of your location", [], mayday=True,
       board=B29b + ["Engine 29: 15:49:52 \"29 I can't get out\"."], role="command")

# --- CDC Stacks 163387 ---------------------------------------------------------------------------------------
listen("S163387", "03:06", "Engine 73 firefighter/EMT", "Command",
       "Engine 73 can't breathe, I can't breathe. Engine 73 Pak.",
       [crew("Engine 73", status="needs_help")], mayday=True,
       board=["Engine 73: MAYDAY 03:02 by the firefighter/EMT (trapped)."])

# ------------------------------------------------------------------------------------------------------------
# MAYDAY_LUNAR: Mayday transmissions quoted above. TAGS are either absent (no tag data, as in the real
# incident) or reconstructed from where NIOSH says the member was found. Names: the reports give none.
# Rules: data/prompts/MAYDAY_LUNAR.txt.
# ------------------------------------------------------------------------------------------------------------
NO_TAGS = []
lunar("F2018-13", "e101", [("02:20:11", "E101A", "Mayday, Mayday, Mayday. E101B is in the basement to the left."),
                           ("02:20:31", "E101A", "101 is in the basement now, I believe he's in the basement now."),
                           ("02:21:05", "E101A", "He's in the basement, hoseline trying to pull him up, go through "
                                                 "the basement.")],
      NO_TAGS, [], "unknown, last radio: floor -1", "Engine 101", "unknown", "RIT", "location unknown",
      "last radio: floor -1", note="Member went down into the basement (fell): RIT.")
lunar("F2021-14", "e251-first", [("17:00", "E251A", "Mayday, Mayday, Mayday, Engine 251A has fallen through the floor "
                                                    "in the fire room.")],
      NO_TAGS, [], "unknown, last radio: fire room", "Engine 251", "unknown", "RIT", "location unknown", "unknown",
      note="Fell through the floor: RIT. No floor or side stated: target unknown.")
lunar("F2021-14", "e251-tag", [("17:00", "E251A", "Mayday, Mayday, Mayday, Engine 251A has fallen through the floor "
                                                  "in the fire room."),
                               ("17:01", "E251A", "I am in the basement."),
                               ("17:08", "E251A", "I think I'm in the C corner. They hit the fire. Now I'm stuck, and "
                                                  "I'm burning up.")],
      ["Engine 251, captain (name not given): floor -1, charlie side, depth unknown, confidence medium"],
      ["floor collapse in the fire room, floor 1 Charlie side (OPSAC900, 17:00)"],
      "floor -1, charlie side", "Engine 251", "unknown", "RIT", "basement charlie", "floor -1 charlie",
      note="Tag reconstructed from where the RIT found the captain (basement, Charlie side).")
lunar("F2010-18", "l11", [("16:13", "Ladder 11 officer", "Mayday-Mayday-Mayday, we're trapped on the rear stairs."),
                          ("16:16", "Rescue 5 Bravo", "Mayday, Mayday... Rescue 5 Bravo command we have a downed fire "
                                                      "fighter rear steps. Mayday-Mayday-Mayday fire fighter down rear "
                                                      "steps, 2nd floor.")],
      NO_TAGS, [], "unknown, last radio: floor 2 charlie", "Ladder 11", "unknown", "RIT", "location unknown",
      "last radio: floor 2 charlie", note="Trapped: RIT. 'rear steps, 2nd floor' read as floor 2, Charlie side.")
lunar("F2014-14", "l119", [("21:28", "Ladder 119 lieutenant", "Mayday, Mayday, Mayday")],
      NO_TAGS, [], "unknown, last radio: none", "Ladder 119", "unknown", "unknown", "location unknown", "unknown")
lunar("F2017-14", "l35", [("21:28:16", "Ladder 35 Fire Fighter 2", "MAYDAY, MAYDAY.")],
      NO_TAGS, ["fire in the roof trusses (Engine 35, 21:27)"], "unknown, last radio: none", "Ladder 35", "unknown",
      "unknown", "location unknown", "unknown")
lunar("F2021-20", "e94", [("02:17", "Engine 94 Nozzle", "Mayday, Mayday, Mayday")],
      NO_TAGS, [], "unknown, last radio: none", "Engine 94", "unknown", "unknown", "location unknown", "unknown")
lunar("F2014-09", "e33-first", [("14:49:45", "Engine 33 lieutenant", "E33 has a Mayday in the basement.")],
      NO_TAGS, [], "unknown, last radio: floor -1", "Engine 33", "unknown", "unknown", "location unknown",
      "last radio: floor -1")
lunar("F2014-09", "e33-trapped", [("14:49:45", "Engine 33 lieutenant", "E33 has a Mayday in the basement."),
                                  ("14:51", "Engine 33 lieutenant", "We need water now; charge E33's pipe."),
                                  ("14:52", "Engine 33 lieutenant", "Both of us are trapped in the basement toward the "
                                                                    "front of the building. We got the water but my "
                                                                    "line is burnt through. You have got to charge our "
                                                                    "line.")],
      NO_TAGS, ["wind-driven fire from the rear (Charlie side) basement level"],
      "unknown, last radio: floor -1 alpha", "Engine 33", "unknown", "RIT", "location unknown",
      "last radio: floor -1 alpha", note="Trapped and asking for water: trapped takes precedence (RIT).")
lunar("F2019-18", "l5-tag", [("01:27:36", "Ladder 5 officer", "Mayday, Mayday, Mayday."),
                             ("01:27:44", "Ladder 5 officer", "Fire is all around us, we are blocked. We do not have "
                                                              "PAR. It is very hot up here."),
                             ("01:31:10", "Ladder 5", "We need a line.")],
      ["Ladder 5, lieutenant (name not given): floor 3, charlie side, depth unknown, confidence medium"],
      ["fire in the floor-3 rear stairwell (Rescue 1, 01:27)"],
      "floor 3, charlie side", "Ladder 5", "unknown", "RIT", "floor 3 charlie", "floor 3 charlie",
      note="Tag reconstructed (lieutenant at a floor-3 Charlie-side window). Blocked = trapped: RIT.")
lunar("S163342", "l5", [("04:46:04", "Ladder 5 officer", "Mayday, Mayday, Mayday. Ladder 5 to Command, we are on the "
                                                         "2nd floor."),
                        ("04:46:20", "Ladder 5 officer", "We are on Division 2. My access to the front stairwell is cut "
                                                         "off. I do not have an exit, and we cannot find our way out. We "
                                                         "need a line to the front stairwell.")],
      NO_TAGS, [], "unknown, last radio: floor 2", "Ladder 5", "unknown", "RIT", "location unknown",
      "last radio: floor 2", note="Cannot find the way out (lost) takes precedence over the hose request: RIT.")
lunar("S163438", "e1", [("23:44", "Engine 1 lieutenant", "Negative, command, I can't do it, cause I had stuff fall on "
                                                         "the hoseline and I'm disoriented on it. Please send help.")],
      NO_TAGS, ["fire spreading above the ceiling; heavy flames through the roof toward the C side"],
      "unknown, last radio: none", "Engine 1", "unknown", "RIT", "location unknown", "unknown",
      note="Disoriented (lost) and asks for help: RIT. 'on the hoseline' is not a floor or side.")
lunar("F2021-11", "e6-tag", [("01:16", "Engine 6 Hydrant", "Mayday, Mayday, Mayday, Engine 6 Hydrant"),
                             ("01:17", "Engine 6 Lieutenant", "I have a firefighter down on the 2nd floor.")],
      ["Engine 6, Hydrant position (name not given): floor 2, alpha side, 1 m in, confidence medium"],
      [], "floor 2, alpha side, ~1 m in", "Engine 6", "unknown", "RIT", "floor 2 alpha", "floor 2 alpha",
      note="Tag reconstructed: found under the Alpha-side living room windows on floor 2. Firefighter down: RIT.")
lunar("F2024-06", "l20", [("23:06", "Command", "We have a positive Mayday."),
                          ("23:06", "OEC", "Command you had a mayday, possibly L20D.")],
      NO_TAGS, ["collapse on the Delta side (Engine 20, 23:05)"], "unknown, last radio: none", "Ladder 20", "unknown",
      "unknown", "location unknown", "unknown",
      note="Unit from dispatch's guess 'possibly L20D', the only unit named on the radio.",
      check="The truth follows the radio, as the prompt asks. In the real incident the members caught by the "
            "collapse were from Engine 23 (E23A declared the Mayday), so the radio was wrong here.")
lunar("F2025-09", "q24", [("13:52", "Quint 24 officer", "going to go ahead and call a Mayday")],
      NO_TAGS, [], "unknown, last radio: none", "Quint 24", "unknown", "unknown", "location unknown", "unknown")
lunar("S228517", "e29-tag", [("15:49:18", "E29 lieutenant", "E46 - Mayday, Mayday, Mayday"),
                             ("15:49:35", "E29 lieutenant", "E29, Mayday, Mayday, Mayday, first floor"),
                             ("15:49:52", "E29 lieutenant", "29 I can't get out")],
      ["Engine 29, lieutenant (name not given): floor 1, alpha side, 1 m in, confidence medium"],
      ["heavy fire in three dwellings on the Charlie side"], "floor 1, alpha side, ~1 m in", "Engine 29", "unknown",
      "RIT", "floor 1 alpha", "floor 1 alpha",
      note="First call named E46 by mistake and was corrected to E29; tag reconstructed from where the lieutenant "
           "was found, just inside the front door. Cannot get out (trapped): RIT.")
lunar("S163387", "e73", [("03:06", "Engine 73 firefighter/EMT", "Engine 73 can't breathe, I can't breathe. Engine 73 "
                                                                "Pak.")],
      NO_TAGS, ["fire came up the basement stairs into the floor-1 kitchen"], "unknown, last radio: none",
      "Engine 73", "out", "unknown", "location unknown", "unknown", note="'can't breathe' labelled air out.")


# ------------------------------------------------------------------------------------------------------------
# Rendering (same section layout as data/out: BUILDING, ROSTER, then TRANSMISSION or HAZARDS/RADIO/TAGS)
# ------------------------------------------------------------------------------------------------------------
def building(rid: str) -> str:
    rep = R[rid]
    return "\n".join(["BUILDING",
                      f"Building niosh-{rid}: {rep['building']}. {cap(rep['floors'])}.",
                      SIDES,
                      f"Flats: {rep['flats']}."])


def cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def roster(rid: str, board: list[str]) -> str:
    rep = R[rid]
    lines = ["ROSTER", "Crews:"] + rep["crews"]
    if board:
        lines += ["Board:"] + board
    return "\n".join(lines)


def system_prompt(task: str) -> str | None:
    try:
        txt = (PROMPTS / f"{task}.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return txt or None


def messages(task: str, user: str, truth: dict) -> list[dict]:
    msgs = []
    sp = system_prompt(task)
    if sp:
        msgs.append({"role": "system", "content": sp})
    msgs.append({"role": "user", "content": user})
    msgs.append({"role": "assistant", "content": json.dumps(truth, ensure_ascii=False)})
    return msgs


def meta_common(rid: str) -> dict:
    rep = R[rid]
    return {"incident_id": f"niosh-{rid}", "building": f"niosh-{rid}", "split": "test_real",
            "source_url": rep["url"], "source_title": rep["title"], "labelled_by": LABELLED_BY,
            "checked_by": CHECKED_BY, "floor_numbering": "us_ground_1"}


def call_flags(ln: dict) -> dict:
    return {"mayday": bool(ln["call"]), "way_out_request": False}


def listen_truth(ln: dict) -> dict:
    """agent-1's truth, with the Mayday flags of MAYDAY_RULE ("traffic" = agent-1's own flags)."""
    t = dict(ln["truth"])
    if MAYDAY_RULE == "call":
        t.update(call_flags(ln))
    return t


def listen_example(i: int, ln: dict) -> dict:
    truth = listen_truth(ln)
    if call_flags(ln) == ln["agent1"]:
        label_check = f"{CHECKED_BY}: agrees"
    elif MAYDAY_RULE == "call":
        label_check = f"{CHECKED_BY}: corrected (mayday/way_out call rule)"
    else:
        label_check = f"{CHECKED_BY}: agrees under the traffic rule (mayday/way_out)"
    user = "\n\n".join([building(ln["report"]), roster(ln["report"], ln["board"]),
                        f"TRANSMISSION\n[{ln['time']}] {ln['frm']} to {ln['to']}: {ln['text']}"])
    meta = {"task": "RADIO_LISTEN", **meta_common(ln["report"]), "label_check": label_check, "quote": ln["quote"],
            "truth": truth, "id": f"real-listen-{i:03d}", "speaker": ln["frm"], "speaker_role": ln["role"],
            "time": ln["time"], "note": ln["note"], "check_note": ln["check"], "mayday_rule": MAYDAY_RULE,
            "flags_by_rule": {"traffic": ln["agent1"], "call": call_flags(ln)}}
    return {"messages": messages("RADIO_LISTEN", user, truth), "meta": meta}


def lunar_example(i: int, lu: dict) -> dict:
    hazards = "\n".join(lu["hazards"]) if lu["hazards"] else "none"
    radio = "\n".join(f"[{t}] {who}: {txt}" for t, who, txt in lu["radio"])
    tags = "\n".join(lu["tags"]) if lu["tags"] else "no tag data"
    user = "\n\n".join([building(lu["report"]), roster(lu["report"], []), f"HAZARDS\n{hazards}", f"RADIO\n{radio}",
                        f"TAGS\n{tags}"])
    meta = {"task": "MAYDAY_LUNAR", **meta_common(lu["report"]), "label_check": f"{CHECKED_BY}: agrees",
            "quote": "verbatim", "truth": lu["truth"], "id": f"real-lunar-{i:03d}", "case": lu["key"],
            "tag": "reconstructed from report" if lu["tags"] else "none", "note": lu["note"],
            "check_note": lu["check"]}
    return {"messages": messages("MAYDAY_LUNAR", user, lu["truth"]), "meta": meta}


ENUM = {"flat_status": {"searched_empty", "people_found", "fire", "smoke"},
        "side": {"alpha", "bravo", "charlie", "delta", None},
        "task": {"primary search", "fire attack", "ladder", "rescue", "exit", None},
        "crew_status": {"ok", "needs_help", "out"},
        "air": {"low", "ok", "out", "unknown"}, "resources": {"RIT", "ladder", "hose", "unknown"}}


def check(ex: dict) -> None:
    t = ex["meta"]["truth"]
    if ex["meta"]["task"] == "RADIO_LISTEN":
        assert set(t) == {"updates", "hazard", "mayday", "way_out_request"}, t
        crews = [u for u in t["updates"] if u["type"] == "crew"]
        assert len(crews) <= 1, ("one crew update per transmission", t)
        seen_crew = False
        for u in t["updates"]:
            if u["type"] == "flat":
                assert not seen_crew, ("flat updates come first", t)
                assert u["status"] in ENUM["flat_status"], u
                assert (u["people"] == 0) if u["status"] == "searched_empty" else True, u
                assert u["people"] is None if u["status"] in ("fire", "smoke") else True, u
            else:
                seen_crew = True
                assert u["side"] in ENUM["side"] and u["task"] in ENUM["task"], u
                assert u["status"] in ENUM["crew_status"], u
                assert u["floor"] is None or isinstance(u["floor"], int), u
        if t["hazard"] is not None:
            assert set(t["hazard"]) == {"what", "where", "source"}, t["hazard"]
        assert ex["messages"][-1]["content"] == json.dumps(t, ensure_ascii=False), "assistant message = truth"
        if MAYDAY_RULE == "call":
            assert t["way_out_request"] is False and t["mayday"] == ex["meta"]["flags_by_rule"]["call"]["mayday"]
    else:
        lu = t["lunar"]
        assert lu["air"] in ENUM["air"] and lu["resources"] in ENUM["resources"], lu
        assert t["proposal"]["needs_confirm"] is True
        if ex["meta"]["tag"] == "none":
            assert lu["location"].startswith("unknown, last radio:"), lu
        assert t["say"].startswith("Command from Mayday:"), t["say"]


def main(argv: list[str] | None = None) -> int:
    global MAYDAY_RULE
    argv = sys.argv[1:] if argv is None else argv
    if "--mayday-rule" in argv:          # traffic (default) or call; see MAYDAY_RULE
        MAYDAY_RULE = argv[argv.index("--mayday-rule") + 1]
    assert MAYDAY_RULE in ("traffic", "call"), MAYDAY_RULE
    rows = [listen_example(i + 1, ln) for i, ln in enumerate(LINES)]
    rows += [lunar_example(i + 1, lu) for i, lu in enumerate(LUNARS)]
    for r in rows:
        check(r)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    n_l = sum(r["meta"]["task"] == "RADIO_LISTEN" for r in rows)
    n_m = sum(r["meta"]["task"] == "MAYDAY_LUNAR" for r in rows)
    reports = sorted({r["meta"]["incident_id"] for r in rows})
    sys_used = {t: bool(system_prompt(t)) for t in ("RADIO_LISTEN", "MAYDAY_LUNAR")}
    seen, seeds = set(), []
    for ln in LINES:
        k = (ln["report"], ln["time"], ln["text"])
        if k not in seen:
            seen.add(k)
            seeds.append({"report": ln["report"], "time": ln["time"], "from": ln["frm"], "to": ln["to"],
                          "text": ln["text"], "speaker_role": ln["role"], "context": ln["note"],
                          "quote": ln["quote"], "source_url": R[ln["report"]]["url"]})
    for lu in LUNARS:
        for t, who, txt in lu["radio"]:
            k = (lu["report"], t, txt)
            if k not in seen:
                seen.add(k)
                seeds.append({"report": lu["report"], "time": t, "from": who, "to": None, "text": txt,
                              "speaker_role": "crew", "context": lu["note"], "quote": "verbatim",
                              "source_url": R[lu["report"]]["url"]})
    with SEED_OUT.open("w", encoding="utf-8") as fh:
        for r in seeds:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    lt = [r["meta"]["truth"] for r in rows if r["meta"]["task"] == "RADIO_LISTEN"]
    checks: dict[str, int] = {}
    for r in rows:
        checks[r["meta"]["label_check"]] = checks.get(r["meta"]["label_check"], 0) + 1
    print(json.dumps({"out": str(OUT), "examples": len(rows), "RADIO_LISTEN": n_l, "MAYDAY_LUNAR": n_m,
                      "reports": len(reports), "system_prompt_used": sys_used, "seed_lines": len(seeds),
                      "mayday_rule": MAYDAY_RULE, "mayday_true": sum(t["mayday"] for t in lt),
                      "way_out_true": sum(t["way_out_request"] for t in lt), "label_check": checks}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
