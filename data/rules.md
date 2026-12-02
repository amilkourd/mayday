# Mayday data rules

The contract the generator labels by. Labels are computed by code from structured facts, never by a model.
It mirrors `SPEC.md` sections 1 to 4 and adds the conventions the generator needs to be exact.

## 1. Fireground radio dialect (US fireground English)

- Units: Engine 1-9, Ladder 1-3, Truck 1, Rescue 1, Squad 1, Command. Every firefighter has a surname; the
  first member of a crew is the officer (Lt).
- Floors use the building's own numbering, given in the brief: `floors 0-3 (0 = ground)` or
  `floors 1-7 (1 = ground)`. "Division N", "floor N", "Nth floor" all mean floor N. Basement is floor -1:
  "Division B", "basement", "floor minus one". The ground floor is "ground floor" (or "Division 1" when
  ground = 1). "First floor" is never used (ambiguous).
- Sides, seen from the front: alpha = front/address (exit E1), bravo = left, charlie = rear, delta = right.
- Phrases: "primary search negative/complete", "all clear", "water on the fire", "PAR", "RIT",
  "emergency traffic", "Mayday Mayday Mayday", LUNAR = Location, Unit, Name, Air, Resources.
- "Mayday Mayday Mayday" is a distress call. "Engine 4 to Mayday" only addresses this system (its call sign).

## 2. Mayday's own transmissions (RADIO_SPEAK, MAYDAY_LUNAR `say`)

- `<addressee> from Mayday: <facts>, per <source>.` The addressee's call sign comes first.
- At most 12 words. Words are whitespace tokens containing a letter or digit; a unit call sign
  ("Engine 2") counts as one word, as in `bench/scoring.py`.
- Facts only. No filler: please, thank you, sure, okay so, I think, just, basically, um.
- Every stated fact names its source: `per call`, `per tag`, `per Engine 2`, `per plan` (routes), `per Command` (orders).
- Counts in words (`two inside`), flat ids as written (`flat 2.2`), floor -1 spoken as `basement`.
- Never an order unless the input says `confirmed_by_command: true`. Unconfirmed actions are proposals:
  to Command `proposal to search flat 3.1. Confirm?`; to a crew `proposal to search flat 3.1, pending Command.`
  (`proposal: RIT to floor 2 charlie, pending Command.` when the long form does not fit).
- Over 12 words: use `non-ambulatory` for `can't walk`, then drop notes.

| Event | say |
|---|---|
| call_report | `Engine 2 from Mayday: flat 2.2, two inside, one can't walk, per call.` / `... flat 3.1, resident not home, empty, per call.` / `... flat 4.2, resident out, flat empty, per call.` / `... flat 7.1, one still inside, all mobile, per call.` |
| search_result | `Command from Mayday: flat 3.1 searched, empty, per Engine 2.` / `... flat 2.2, two found, per Ladder 1.` |
| tag_position | `Command from Mayday: Engine 7 Russo, floor 3 bravo, per tag.` |
| hazard | `Engine 4 from Mayday: gas cylinders, basement, per Engine 3.` |
| way_out | `Engine 7 from Mayday: way out stair A to E1, per plan.` |
| condition | `Ladder 1 from Mayday: fire in flat 2.1, per call.` |
| action, confirmed | `Ladder 1 from Mayday: ladder to flat 2.2 balcony, per Command.` (also `search flat X`, `withdraw from floor N`, `RIT to floor N side`) |
| action, not confirmed | `Command from Mayday: proposal to send ladder to flat 2.2 balcony. Confirm?` |

## 3. Phone (FLASH_CALL)

Approved advice, the only advice ever given: "Firefighters are on site." "Stay on the line."
"Keep the door closed." "Go to a window and stay low." Besides these, `say` may contain "Understood." and one
question. At most 15 words, calm, no filler, no promise of a rescue time, no evacuation order.

Policy (deterministic, so labels are learnable):
1. Ask the first missing fact, in this order: flat (`What is your flat number?`), status (`Are you inside the
   building now?`), people (`How many people are in the flat?` if the caller is inside, else `Is anyone still
   inside the flat?`), walking (`Can everyone inside walk?`, only if people > 0), smoke (`Is there smoke in the
   flat?`, only if the caller is inside), notes (`Any pets or oxygen tanks inside?`, only if people > 0).
2. Prefix: first Mayday turn or after "when are you coming" -> `Firefighters are on site.`; after an unclear
   turn -> `Stay on the line.`; smoke just reported by a caller inside -> `Go to a window and stay low.` (inside)
   or `Keep the door closed.` (door); else nothing.
3. Nothing missing -> `done: true` and closing advice, no question: caller inside -> `Firefighters are on site.
   Keep the door closed. Stay on the line.` (smoke inside: `Go to a window and stay low.` instead of the door
   line); caller out or not home -> `Understood. Firefighters are on site.`

Facts = what the call has established so far:
- `flat`: the dialled flat until the resident states another one (the phone list can be wrong); null for an
  incoming call until stated.
- `status`: the caller's own position: `inside` (in the building), `out`, `not_home`, else `unknown`.
- `people_inside`: everyone still in the flat, caller included; null until stated.
  "me and my husband" = 2, "me and my two kids" = 3, "my mother is still inside" (caller out) = 1.
- `cannot_walk`: among people inside; null until stated; 0 when `people_inside` is 0.
- `smoke`: `none`, `door` (under the door / hallway), `inside` (in the flat), else `unknown`.
- `notes`: items mentioned, from `oxygen tank, wheelchair, dog, cat, bird`, in that order, `", "`-joined, `""` if none.

## 4. JSON shapes (the assistant message is always exactly one JSON object)

```json
FLASH_CALL   {"say": "...", "facts": {"flat": "2.2", "status": "inside", "people_inside": 2, "cannot_walk": 1,
              "smoke": "door", "notes": "oxygen tank"}, "done": false}
RADIO_LISTEN {"updates": [{"type": "flat", "flat": "3.1", "status": "searched_empty", "people": 0},
                          {"type": "crew", "unit": "Engine 2", "floor": 3, "side": null, "task": "primary search", "status": "ok"}],
              "hazard": null, "mayday": false, "way_out_request": false}
RADIO_SPEAK  {"say": "Engine 2 from Mayday: flat 2.2, two inside, one can't walk, per call."}
MAYDAY_LUNAR {"lunar": {"location": "floor 2, charlie side, ~6 m in", "unit": "Engine 2", "name": "Rodriguez",
                        "air": "low", "resources": "RIT"},
              "say": "Command from Mayday: Mayday Engine 2 Rodriguez, floor 2 charlie, low air.",
              "proposal": {"action": "send_rit", "target": "floor 2 charlie", "needs_confirm": true}}
RECONCILE    {"conflicts": [{"flat": "2.2", "issue": "call said 2 inside, 1 confirmed out", "missing": 1}],
              "proposals": [{"action": "search", "target": "flat 2.2", "reason": "1 resident unaccounted, cannot walk",
                             "needs_confirm": true}]}
```

## 5. Label rules per task

Flat ids are written as in the building brief: `2.2`, `3B`, `304`, `12` (apartment numbering), never with
"flat"/"apartment".

**RADIO_LISTEN.** Only facts stated in this transmission. Flat updates first, in the order heard:
`people` = 0 for searched_empty, the count for people_found, null for fire/smoke. Then one crew update for the
unit the transmission is about (the speaker, or the addressee of a Command order); none for a pure hazard
warning or an acknowledgement. Crew `floor` = floor stated, else the floor of the flat they report on, else
null. `side` only if stated. Task: search report = primary search; victims found or brought out = rescue;
fire/water = fire attack; ladder work = ladder; exiting or asking the way out = exit; else null. Status:
needs_help for a Mayday or a call for help; out when the crew says it is out of the building; else ok.
`hazard.where`: `floor N`, `flat X` or `alpha side`; `hazard.source` = the speaking unit.

**MAYDAY_LUNAR.** `location` only from the tag of that firefighter: `floor N, <side> side, ~D m in`, even when
the radio says another floor. No fix: `unknown, last radio: floor N <side>` (what the radio said) or
`unknown, last radio: none`. `unit`/`name` from radio, tag or roster (a garbled name maps to the roster spelling;
`unknown` when nothing identifies the person). `air` = latest stated (`low`, `ok`, `out`), else `unknown`.
`resources`: lost, trapped, pinned, fell, entangled = RIT; cut off at a window / asks for a ladder = ladder;
asks for water or a line = hose; nothing said = unknown. Proposal: `send_ladder` if resources is ladder, else
`send_rit`; target from the tag (`floor N side`), else `last radio: floor N side`, else `unknown`.
`say`: `Command from Mayday: Mayday <unit> <name>, <floor N side | location unknown>, <low air | air ok |
no air | air unknown>.`

**RECONCILE.** One conflict per flat, ordered by the flat's call: call said N inside, crews found (or confirmed
out) K < N -> `call said N inside, K found` / `K confirmed out`, missing N-K; call said N inside, search
negative -> `call said N inside, search negative`, missing N; call said 0 inside, crews found K ->
`call said 0 inside, K found`, missing 0. Proposals in this order: send_rit (tag no motion or missed PAR;
target `floor N side`), withdraw (ceiling sagging / weak floor; target `floor N`), send_ladder (people
unaccounted or unsearched while at a window; target `flat X`), search (unaccounted, search negative, or
reported inside and not searched; target `flat X`), read_hazard (new hazard on the radio; target `all units`).
Every proposal has `needs_confirm: true`. Reasons never mention fire or smoke absent from the input.
