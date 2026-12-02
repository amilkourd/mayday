# Mayday data

Synthetic, code-labelled training and test data for the five Mayday tasks (FLASH_CALL, RADIO_LISTEN,
RADIO_SPEAK, MAYDAY_LUNAR, RECONCILE). Every label is computed by code from a simulated incident; models only
ever rewrite what people say (teacher verbalizer), and a code check throws out any rewrite that changes a fact.
The rules the labels follow are in [`rules.md`](rules.md); the shared contract is `../SPEC.md`.

## Files

| Path | What |
|---|---|
| `rules.md` | Radio dialect, approved phone script, JSON shapes, label rules |
| `prompts/<TASK>.txt` | System prompts, identical for training and bench |
| `generator.py` | Buildings (TU Wien + procedural), incidents with ground truth, candidate examples per task |
| `verbalize.py` | Template verbalizer + ASR-style noise; teacher client and drift check |
| `build.py` | CLI: selects examples per split and writes `out/` |
| `validate.py` | Checks every line: JSON parses and equals `meta.truth`, schema, word limits, script, safety |
| `out/` | Generated data (gitignored; rebuild with one command) |

## Build

```bash
cd data
uv run python build.py --n-incidents 2000 --verbalizer template --splits train,test_unseen,test_mayday
uv run python validate.py
```

The build is deterministic (seeded) and takes a few seconds. Output: `out/<split>_<task>.jsonl` and
`out/manifest.json`. Options: `--per-incident` (train examples per incident, default 10), `--test-incidents`,
`--mayday-n`.

| Split | Buildings | FLASH_CALL | RADIO_LISTEN | RADIO_SPEAK | MAYDAY_LUNAR | RECONCILE | Total |
|---|---|---|---|---|---|---|---|
| train | 1998 procedural layouts (2000 incidents) | 7000 | 6000 | 3000 | 2000 | 2000 | 20000 |
| test_unseen | 54 held-out layouts + TU Wien (41% of lines) | 300 | 300 | 150 | 100 | 150 | 1000 |
| test_mayday | 42 held-out layouts + TU Wien (44% of lines) | | | | 100 | | 100 |

Every train example is under about 1,300 tokens (RECONCILE is the longest).

## Line format

```json
{"messages": [{"role": "system", "content": "<prompts/TASK.txt>"},
              {"role": "user", "content": "BUILDING ... (task sections)"},
              {"role": "assistant", "content": "<one JSON object>"}],
 "meta": {"task": "RADIO_SPEAK", "incident_id": "train-gen-123-7", "building": "tuwien|gen-123",
          "split": "train|test_unseen|test_mayday", "truth": {...},
          "check": {"addressee": "Engine 2", "order": false, "confirmed_by_command": false}}}
```

`meta.truth` is exactly the assistant JSON. `meta.check` is optional context: the addressee and order
flags for RADIO_SPEAK, and tag/radio floors for MAYDAY_LUNAR.

User messages start with a compact building brief (floors and numbering, flats and their sides, stairs, exits,
ladder access), then the task sections:
- FLASH_CALL: `CALL` header (outgoing to a listed flat, or incoming 112) and `CONVERSATION` so far.
- RADIO_LISTEN: `ROSTER` (flats board + crews), `TRANSMISSION`.
- RADIO_SPEAK: `EVENT` (JSON), `addressee:`, `confirmed_by_command:`.
- MAYDAY_LUNAR: `ROSTER` (crews with members), `HAZARDS`, `RADIO` (Mayday + follow-ups + other traffic), `TAGS`.
- RECONCILE: `ROSTER`, `EVENTS` (calls, radio, tags, oldest first).

## Buildings and incidents

- **TU Wien** (`../building/tuwien/building.json`): floors 0-3, basement -1, flats 0.1-3.1, stair A, exits E1
  (front, alpha) and E2 (garage ramp, bravo), balconies on floors 1-3. Used only in the test splits.
- **Procedural layouts** (`gen-<seed>`): 2-12 storeys, ground floor numbered 0 or 1, optional basement,
  2-8 flats per floor, 1-2 stairs, flat naming `3.2`, `3B`, `304` or `apartment 12`. Layout seeds
  900001-900060 are held out; train rejects any layout whose signature (style, numbering, floors, basement,
  flats per floor, stairs) matches a held-out one.
- **Incident**: fire origin (flat or basement room), smoke spread per flat (none/door/inside), households
  (caller inside/out/not home, who else is inside, who cannot walk, pets, oxygen, at the window, phone list
  possibly wrong), 3-7 crews with surnames and tag ids, hazards, and a Mayday in about half of the incidents
  (cause, air, tag fix or no fix). Test splits draw crew names from 20 surnames never used in train plus 20 train
  surnames (residents: 15 + 15), so about half of the named firefighters in test are new names.

## Verbalizers

- **template**: varied templates (native and non-native residents, panic, radio jargon), spoken disfluencies
  and ASR-style noise at three levels (clean/light/heavy): dropped function words, homophones, numbers as words
  (`2.2` -> "two point two", `304` -> "three oh four", `Engine 2` -> "engine to"), clipped radio starts,
  lowercase unpunctuated transcripts, misspelled surnames in Mayday traffic (labels keep the roster spelling).
  Truth-bearing spans are protected: noise may re-spell them, never drop or change them.
- **teacher**: an OpenAI-compatible model rewrites the clean template line in the speaker's own words.
  `--teacher-endpoint auto` (default) uses Token Factory (`NEBIUS_API_KEY`, model found via `GET /v1/models`,
  thinking off with `chat_template_kwargs.enable_thinking=false`) for a sample of at most 500 examples, and the
  `teacher` entry of `../serve/endpoints.json` on Modal (bearer `MAYDAY_SERVE_TOKEN`) above that; Token Factory
  refuses more than 500 (SPEC section 0). The Modal teacher scales to zero: the first call waits for the cold
  start (about 5 min, redirects followed). Async, concurrency 64, retries with backoff, resumable cache
  `out/teacher/teacher_cache.jsonl` written as results arrive; each record names its endpoint and a run only
  reuses its own endpoint's records, so nothing served elsewhere is reported as Token Factory. `check_drift()`
  rejects a rewrite when the numbers (counts, floors incl. ordinals, unit numbers, flat ids, in order), unit
  names, surnames or "Mayday" differ from the template line, when a label cue appears or vanishes (sides,
  basement/ground, smoke, fire, pets, can't walk, hazards, door/hallway, search result, help, way out, exiting,
  Mayday cause and air), or when Mayday's own question is echoed into the resident's line. A rejected line keeps
  its template text. The template noise is then applied on top.

```bash
uv run python build.py --verbalizer teacher --splits train --n-incidents 2000 --teacher-limit 200   # Token Factory sample
uv run python build.py --verbalizer teacher --splits train --n-incidents 2000 --teacher-limit 0 --teacher-endpoint modal   # full pass, Modal teacher
```

Teacher output goes to `out/teacher/<split>_<task>.jsonl`, with `out/teacher/teacher_stats.json`
(endpoint, model, accepted/rejected counts, drift-rejection rate, reasons). These files are rewrites of a subset
of the same train examples (same incident ids and truths, different wording), so they can replace or
supplement those lines. RADIO_SPEAK has no human speech and is never sent to the teacher. Current sample: 200
examples, 413 utterances, Token Factory `nvidia/Nemotron-3.5-Super-VL`, 13 rejected for drift (3.1%: 5 echoed
questions, 3 changed counts, 2 "Mayday" added, 2 "fire" dropped, 1 "smoke" added).

## Checks

- `validate.py`: assistant JSON == `meta.truth` for every line, system prompt == `prompts/<task>.txt`, enums
  and key sets, FLASH_CALL say <= 15 words / one question / approved script only, radio say <= 12 words /
  addressee first / source named / no unconfirmed order, every proposal `needs_confirm: true`, LUNAR location
  taken from the tag input, no fire/smoke in RECONCILE reasons unless in the input, duplicates.
- `build.py` also checks each candidate's clean text before noise (flats and units in the truth are in the
  transmission, Mayday flag matches the words, names are in the input).
- Bench scorer agreement: every truth scores f1 = 1, format_ok = 1, unsafe = 0 against itself:

```bash
PYTHONDONTWRITEBYTECODE=1 uv run python -c "import sys,glob,runpy; sys.argv=['s','--selfcheck']+glob.glob('out/*.jsonl'); runpy.run_path('../bench/scoring.py', run_name='__main__')"
```
