# Mayday app

The product's face: every screen, on the real building, fed by events.

```bash
npm install
npm run dev        # http://localhost:3000
```

| Address | Screen |
|---|---|
| `/` | Front door |
| `/board` | Command tablet: the building, flats, crews, orders, hazards, radio, the call drawer and the Mayday takeover |
| `/mayday` | The Mayday takeover on its own |
| `/timeline` | Every event with its time and source |
| `/report` | After-action report, every sentence linked to its log line |
| `/incidents` | Past incidents (HQ) |
| `/bench` | Fireground Bench |
| `/stage` | Live triangulation for the pitch |
| `/how` | How it works |

## Where the data comes from

- `data/building.json`: the TU Wien IFC package, slimmed, with English labels. Rebuild it with
  `python3 scripts/make_building.py` (reads `../building/tuwien/building.json`).
- `data/replay.json`: the 2:10 exercise as events in the shared format (`lib/events.ts`). Every position, the ladder
  point and the way out are computed by the route finder, never typed in. Rebuild it from the package that holds the
  route finder: `uv run python <this folder>/scripts/make_replay.py`.
- `data/bench.json`: the bench's real results. Refresh it with `python3 scripts/sync_bench.py` before a deploy.

- `data/models.json`: the five system prompts, the building brief as the models saw it in training, and the Token
  Factory model ids. No key and no endpoint address. Refresh it with `python3 scripts/sync_models.py`.

The app only reads events: `lib/replay.ts` plays the file on a clock and `reduce()` in `lib/events.ts` turns the
events so far into flats, crews, orders, hazards, the Mayday and the route.

## The live path

On the Board the models answer live. The exercise file keeps what comes from the scene (resident answers, radio in,
tag positions, Command's taps). Everything a model says is made on the spot (`lib/live.ts`):

| Scene event | Job | Model | Becomes |
|---|---|---|---|
| A resident answers | `FLASH_CALL` | Seraph Flash | the flat's facts, a hazard card if the notes name one |
| A crew transmits (or you type a line in the Radio box) | `RADIO_LISTEN` | Seraph Flash | flat updates, hazards, the Mayday flag |
| A Mayday | `MAYDAY_LUNAR` | Seraph 120B | the LUNAR report and the proposed order |
| Command confirms an order | `RADIO_SPEAK` | Seraph Flash | the line that goes out on the radio |

`app/api/model/route.ts` is the only door to the models and holds the keys: `MAYDAY_SERVE_TOKEN` (our endpoints)
and `NEBIUS_API_KEY` (Token Factory). Locally it reads them from the repository's `.env`, and the endpoint addresses
from `serve/endpoints.json`. On the host all four are environment variables: `MAYDAY_SERVE_TOKEN`, `NEBIUS_API_KEY`,
`SERAPH_FLASH_URL`, `SERAPH_120B_URL` (the last two end in `/v1`). With none of them set, the Board plays the recording. Each job tries our Seraph endpoint first (4 s for Flash, 5 s for 120B), then the untrained
Nemotron on Nebius Token Factory, then lets the recorded events for that moment pass, marked `recorded`.
Every event a model made carries `data.by` (which model, how many milliseconds).

Code keeps what code owns: tag positions, the route, where a hazard sits on the plan, and the checks in
`lib/live.ts` (a line that names no unit changes nothing; a search never erases what a call said; a radio line off
format is not sent; the word "Mayday" opens a Mayday whatever the model says; the closing count is read off the roster).

Still from the file: Seraph's questions on the phone, the proposals for the ladder, the hazard read-out and the way
out, the guide lookup on the hazard card, and the route itself (computed offline by the route finder). The Timeline,
the Report and the Incidents list read the recorded exercise.

The endpoints scale to zero. Before a demo: `uv run serve/ctl.py warm seraph-flash seraph-120b` (and `cold` after).

Building model: TU Wien, CC BY 4.0.
