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

The app only reads events: `lib/replay.ts` plays the file on a clock and `reduce()` in `lib/events.ts` turns the
events so far into flats, crews, orders, hazards, the Mayday and the route. The incident server will feed the same
store.

Building model: TU Wien, CC BY 4.0.
