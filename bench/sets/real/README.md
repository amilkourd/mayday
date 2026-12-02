# test_real: real fireground radio from NIOSH fatality reports

`test_real.jsonl` holds 91 examples: 74 RADIO_LISTEN and 17 MAYDAY_LUNAR. Every transmission in them is a
radio line quoted in a NIOSH Fire Fighter Fatality Investigation and Prevention Program (FFFIPP) report. The
reports are US government works in the public domain. 17 reports are used.

- **Labels:** written by one AI agent (`meta.labelled_by: "agent-1"`) and checked by a second AI agent
  (`meta.checked_by: "agent-2"`, result in `meta.label_check`, remarks in `meta.check_note`). See "Label check"
  below. They are not hand-labelled by firefighters.
- **Rebuild:** `uv run --no-project --python 3.12 python bench/sets/real/build_test_real.py`. The script
  holds every quote, roster and label, so the set can be reviewed and rebuilt from one file. It also writes
  `data/seeds/niosh_radio_lines.jsonl`, the 75 distinct quoted lines with speaker, addressee, time, context,
  quote status and source URL. `--mayday-rule call` builds the prompt-literal variant (see "Label check").
- **System prompt:** each example uses `data/prompts/<TASK>.txt` as its system message if the file exists at
  build time, and has none otherwise.

## Format

Same as `data/out` (SPEC section 4). The user message has the same sections as the generated data:
`BUILDING`, `ROSTER`, then `TRANSMISSION` (RADIO_LISTEN) or `HAZARDS`, `RADIO`, `TAGS` (MAYDAY_LUNAR). The
assistant message is the truth JSON. `meta` holds:

- `task`, `incident_id` / `building` (`niosh-<report>`), `split: "test_real"` and `truth`
- `source_url`, `source_title`, `labelled_by`, `checked_by`, `label_check`, `check_note`, and `quote`
  (`verbatim`, or how the line is not)
- for RADIO_LISTEN, `mayday_rule` and `flags_by_rule`: the `mayday` and `way_out_request` values under both
  rules described in "Label check"
- `speaker`, `speaker_role` (crew, command or dispatch), `time` and `note`, which gives the reason for any
  non-obvious label
- for MAYDAY_LUNAR, `tag`: `none` or `reconstructed from report`

## How the inputs were built

- **Transmissions** are copied verbatim, with the speaker and addressee in front as NIOSH gives them:
  `[02:20:11] E101A to Command: ...`. NIOSH's own bracketed or parenthetical annotations inside quotes are
  removed, and each removal is noted in `meta.note`. Other changes are typography only: curly quotes,
  1/2 written for the half sign, "..." for the ellipsis character. One line is not fully verbatim
  (`...fire is in the roof where the trusses are.`, F2017-14): NIOSH quotes only "in the roof where the
  trusses are", and "fire is" comes from its timeline. Its `meta.quote` says so.
- **Building briefs and rosters** are reconstructed from the same report. Floors use US numbering: ground
  = 1, basement = -1, "Division N" = N. Members are named by riding position (E101B, Engine 6 Hydrant),
  because the reports give no names.
- **Board lines** in ROSTER give the state a listener would already know before the line, for example a
  Mayday declared one minute earlier.
- **Tags:** none of these incidents had position tags. 13 LUNAR cases say `no tag data`. In 4 cases a tag
  is reconstructed from where NIOSH says the member was found: floor, side and, when the report allows it, a
  depth. Those cases are marked in `meta.tag` and `meta.note`.

## Labelling rules

RADIO_LISTEN labels follow `data/prompts/RADIO_LISTEN.txt`:

- Flat updates come first. People is 0 for searched_empty and null for fire or smoke.
- Then at most one crew update: the speaker's unit, or the unit an order is addressed to. A group speaker
  like "RIT" is replaced by the member the line is about. Pure hazard warnings and acknowledgements get no
  crew update.
- Floor is the floor stated, or the floor of the flat reported. Side is set only if stated. "Rear" and
  "back" count as Charlie, "front" as Alpha, "C corner" as Charlie. A corner that names two sides gives null.
- Task: search = primary search; victims found or a downed member found = rescue; fire, water or a hoseline =
  fire attack; ladder work = ladder; cannot get out, no exit, or blocked = exit. An RIT assignment on
  standby gets null; an RIT sent in gets rescue.
- Status: needs_help for a Mayday or a call for help, out when out of the building, else ok.
- `mayday` (agent-2, prompt-literal) is true only when the line itself calls, declares or relays a Mayday.
  agent-1's wider traffic rule, kept in `meta.flags_by_rule.traffic` and no longer used, was true for Mayday traffic. That
  covers a Mayday call, a relayed Mayday, Command or dispatch acknowledging or asking about an active Mayday,
  and lines from or about a member in an active Mayday about that emergency. It is false when the member is
  out (resolution), for PAR reports and for all other traffic.
- `way_out_request` (agent-2, prompt-literal) is true only when a crew asks Mayday for the way out, which no
  line here does, so it is false on every line. agent-1's traffic rule (kept in `meta.flags_by_rule.traffic`,
  not used) set it when a crew said it could not get out, had no exit or was blocked. Those lines keep task
  `exit` and status `needs_help`.
- `hazard.where` uses `floor N`, `flat X` or `<side> side` when the line states one. Otherwise it keeps the
  words used (`fire room`, `roof`), or is null.

MAYDAY_LUNAR labels follow `data/prompts/MAYDAY_LUNAR.txt`:

- Location comes only from a tag. With no tag it is `unknown, last radio: floor N <side>` or
  `unknown, last radio: none`. Landmark-only radio such as `fire room` keeps the words.
- Name is always `unknown`, since the reports give no names.
- Air is `out` only for "can't breathe". Otherwise it is unknown, because no line states an air level.
- Resources: lost, trapped, blocked, fell, down or disoriented gives RIT, and takes precedence over a request
  for a line. Nothing said gives unknown.
- `say` uses the template from the prompt. The proposal is send_rit. The target comes from the tag, else
  `last radio: floor N <side>`, else `unknown`.

## Label check (agent-2)

`test_real.jsonl` is the agent-2 build: `build_test_real.py --mayday-rule call` plus the corrections in
`label_check_agent2.py`, which rebuilds the set and writes the diff log `label_check.md` (every changed field with
agent-1's value, agent-2's value and the prompt sentence behind it, and the labels kept on a judgment call):

```bash
uv run --no-project --python 3.12 python bench/sets/real/label_check_agent2.py
```

- **Quotes.** All 75 distinct lines were compared with the text of their NIOSH report (timeline tables and
  narrative). 74 match word for word, typography aside; the F2017-14 line above is the exception. One speaker
  is inferred (F2022-09, "We have PAR.": the report gives no sender), as `check_note` says.
- **Labels.** Every truth was re-read against the exact definitions in `data/prompts/RADIO_LISTEN.txt` and
  `data/prompts/MAYDAY_LUNAR.txt`. 35 of 91 examples changed (40 fields); the other 56 agree:
  - `mayday`: the prompt sets it for the distress call itself ("Mayday Mayday Mayday" is a distress call), and
    the generated training data does the same. agent-1 used a wider "Mayday traffic" rule (acknowledgements,
    questions and follow-up lines about an active Mayday all true: 51 of 74). agent-2 keeps true only where the
    line itself calls, declares or relays a Mayday: 17 of 74 (34 lines corrected).
  - `way_out_request`: the prompt sets it when a crew asks Mayday ("you") for the way out. No crew in these
    reports addresses the system, so it is false on every line (5 lines corrected).
  - Crew status: real-listen-024 is itself a Mayday call (Rescue 5 Bravo for a downed fire fighter), so the
    speaker's crew update is `needs_help` ("needs_help for a Mayday or a call for help").
  - All 17 MAYDAY_LUNAR truths, the flat, crew and hazard updates and the reconstructed tags agree with the prompts.
- **`label_check` values:** `agent-2: agrees` or `agent-2: corrected (<fields>)`; `meta.flags_by_rule` keeps both
  agent-1's flags (`traffic`) and agent-2's (`call`). `meta.checked_by` is `agent-2` on every example.
- Anything scored on the agent-1 build must be scored again: the truths changed, so `report.py` marks those runs
  stale.

## Counts

| | count |
|---|---|
| RADIO_LISTEN | 74 (mayday true 17, false 57; way_out_request true 0; hazard set 13; no update 19) |
| RADIO_LISTEN, agent-1's traffic rule (not used) | mayday true 51, false 23; way_out_request true 5 |
| MAYDAY_LUNAR | 17 (no tag 13, reconstructed tag 4) |
| Reports | 17 |
| Speaker role (RADIO_LISTEN) | crew, command and dispatch lines are all included |

The set leans toward Mayday traffic, because NIOSH reports quote the radio mostly around the Mayday.

## Sources (NIOSH FFFIPP)

| id | report | URL |
|---|---|---|
| F2018-13 | Firefighter dies after falling through a floor, residential, Maryland | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face201813.pdf |
| F2021-14 | Captain falls into the basement, large residential, Maryland | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202114.pdf |
| F2010-18 | Career lieutenant and fire fighter found unresponsive, residential, Connecticut | https://stacks.cdc.gov/view/cdc/163519/cdc_163519_DS1.pdf |
| F2014-14 | Career lieutenant dies in cluttered 19th-floor apartment, high-rise, New York | https://stacks.cdc.gov/view/cdc/163402/cdc_163402_DS1.pdf |
| F2017-14 | Career fire fighter dies, arson fire at a commercial strip mall, Texas | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face201714.pdf |
| F2021-20 | Career candidate firefighter, residential basement fire, Illinois | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202120.pdf |
| F2014-09 | Lieutenant and fire fighter die, wind-driven brownstone fire, Massachusetts | https://stacks.cdc.gov/view/cdc/163407/cdc_163407_DS1.pdf |
| F2019-18 | Career lieutenant dies, 3-story multi-family, Massachusetts | https://stacks.cdc.gov/view/cdc/163328/cdc_163328_DS1.pdf |
| F2024-06 | RIT firefighter dies, vacant warehouse, Texas | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202406.pdf |
| S163342 | Career firefighter disoriented, 3-story apartment building, Massachusetts | https://stacks.cdc.gov/view/cdc/163342/cdc_163342_DS1.pdf |
| S163438 | Two career lieutenants killed, assembly hall (15 Feb 2013) | https://stacks.cdc.gov/view/cdc/163438/cdc_163438_DS1.pdf |
| F2021-11 | Firefighter dies, lieutenant injured, multi-family, Connecticut | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202111.pdf |
| S163298 | Career acting fire officer dies from floor collapse, Maryland | https://stacks.cdc.gov/view/cdc/163298/cdc_163298_DS1.pdf |
| F2022-09 | Lieutenant dies from a floor collapse, unpermitted renovations, Illinois | https://www.cdc.gov/niosh/firefighters/programs/pdfs/face202209.pdf |
| F2025-09 | Career firefighter dies, warehouse used as a film studio | https://www.cdc.gov/niosh/firefighters/programs/pdfs/f202509.pdf |
| S228517 | Lieutenant and probationary firefighter die, facepiece lens failure, Maryland | https://stacks.cdc.gov/view/cdc/228517/cdc_228517_DS1.pdf |
| S163387 | Career fire fighter lost and out of air, residential, Pennsylvania | https://stacks.cdc.gov/view/cdc/163387/cdc_163387_DS1.pdf |

Ids starting with `S` are CDC Stacks record numbers, used where the report number was not captured. More
NIOSH incidents, used only for phrasing and scenarios, are listed in `data/seeds/scenarios.jsonl`.
