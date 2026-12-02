<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="app/public/logo/mayday-lockup-white.svg">
    <img src="app/public/logo/mayday-lockup.svg" alt="Mayday" width="300">
  </picture>
</p>

<h3 align="center">Who's inside, and where.</h3>

<p align="center">
  <a href="https://mayday-xi.vercel.app"><b>Live product</b></a> ·
  <a href="https://mayday-xi.vercel.app/board"><b>The Board</b></a> ·
  <a href="https://mayday-xi.vercel.app/bench"><b>Fireground Bench</b></a> ·
  <a href="https://mayday-xi.vercel.app/how"><b>How it works</b></a>
</p>

<p align="center">
  <a href="https://mayday-xi.vercel.app/board"><img src="docs/board.jpg" alt="The Command tablet: every flat and every crew on the real building, 1 minute 35 into the exercise" width="100%"></a>
</p>

When a firefighter calls Mayday, the first question is "where are you?". Today nobody knows for sure.

Mayday lives in the fire truck. A tag on every firefighter puts them on the floor plan. Residents land on the same
plan: Mayday phones every flat and asks who is inside. Two models we trained on NVIDIA Nemotron listen to the radio
and to every call, and keep one live list of who is inside and where. Command confirms every order.

Built in one day at Accel AI Innovate Berlin, 2 December 2026.

## Try it in one minute

1. Open [the Board](https://mayday-xi.vercel.app/board). The exercise plays by itself: 2 minutes 10, seven flats, four crews.
2. Watch the pill next to the replay bar. It names the model that just answered and how long it took.
3. Type a line in the **Radio** box as if you were a crew, for example `Truck 1, propane tanks in the garage`, and press **Transmit**. The hazard card appears.
4. At 01:40 a firefighter calls Mayday. The screen turns red and shows where he is, who he is, his air, and what he needs.

<p align="center">
  <img src="docs/mayday.jpg" alt="The Mayday screen: Location, Unit, Name, Air, Resources, the way out, and two orders waiting for Command" width="100%">
</p>

## What it does

| Moment | What happens | Who does it |
|---|---|---|
| A resident answers the phone | "It's me and my mum, she can't walk" becomes flat 2.2, two inside, one can't walk | Seraph Flash |
| A crew speaks on the radio | "Flat 1.2 primary search negative" becomes flat 1.2, searched, empty | Seraph Flash |
| A firefighter calls Mayday | A complete LUNAR report (Location, Unit, Name, Air, Resources) and a proposed order | Seraph 120B |
| Command taps Confirm | One short line goes out on the radio: call sign first, 12 words, source named | Seraph Flash |
| A firefighter moves | His floor and position on the plan | Code, from the tag |
| A firefighter is lost | The way out, on the building's own plan | Code |

## How it works

```mermaid
flowchart LR
  subgraph Scene
    A["Resident answers"]
    B["Crew radio"]
    D["Command taps Confirm"]
    C["Tags and anchors"]
  end
  A --> R["/api/model"]
  B --> R
  D --> R
  R --> F["Seraph Flash"]
  R --> G["Seraph 120B"]
  F -. "no answer in 4 s" .-> T["Nemotron 3.5 on<br/>Nebius Token Factory"]
  G -. "no answer in 5 s" .-> T
  F --> K["Checks in code"]
  G --> K
  T --> K
  C --> P["Code: positions, route"]
  K --> E["Events"]
  P --> E
  E --> S["The Board"]
```

Everything on screen is built from one list of events. A model never writes to the screen directly: its answer is
one JSON object, code checks it, and only then does it become an event.

The checks that sit between a model and the Board ([`app/lib/live.ts`](app/lib/live.ts)):

- A radio line that names no unit changes nothing.
- A search never erases what a call already said about a flat.
- The word "Mayday" opens a Mayday whatever the model answers.
- The location of a Mayday comes from the tag. With no tag, nothing is invented.
- An order that does not ask for Command's Confirm is dropped.
- A radio line off format (no call sign, too long) is not sent.

## The models

| | Seraph Flash | Seraph 120B |
|---|---|---|
| Built on | NVIDIA Nemotron 3.5 Lightning (30B, 3B active) | NVIDIA Nemotron 3.5 Super VL (120B, 12B active) |
| Job | Reads every phone answer and radio message into facts, and writes the radio line | Builds the LUNAR report on a Mayday and proposes the order |
| Training | LoRA, 1,000 steps over 27,706 examples, 22 minutes on one H200 | LoRA, 500 steps over 4,000 examples, 18 minutes on two B200 |
| Median answer | 0.85 s | 2.0 s |

**Training data without circularity.** Code invents fires with known truth: the building, who is where, which crew
is where, what goes wrong ([`data/generator.py`](data/generator.py), rules in [`data/rules.md`](data/rules.md)).
The labels are the code's facts, so they are exact. A teacher model, Nemotron 3.5 Super VL, only rewrites what
people say into messier speech, and a check rejects any rewrite that changes a fact. The five prompts are in
[`data/prompts/`](data/prompts).

**Nebius Token Factory** is used three ways, all real calls: as the live backup in the product (the Board says which
model answered), for the untrained baselines in the bench, and as the teacher on a 300-example sample of the
training lines.

## Fireground Bench

Our own test, because none existed for this job. Same prompts and same scorer for every model. Every number comes
from a command, and every model's raw answers are in [`bench/results/`](bench/results).

**Fires in buildings never seen in training**

| Model | Facts right | Unsafe orders | Median answer |
|---|---|---|---|
| **Seraph Flash** | **99.7%** | **0.0%** | 0.85 s |
| Nemotron 3.5 Lightning, the same weights before training | 75.3% | 2.5% | 0.78 s |
| gpt-5.4-mini | 85.3% | 0.0% | 1.12 s |
| gpt-oss-120b | 77.1% | 1.0% | 1.62 s |

Seraph Flash and its base are scored on the three Flash jobs (750 examples). The API models are scored on a
300-example sample across all five jobs. [`bench/results/same_examples.json`](bench/results/same_examples.json)
compares models on identical examples.

**100 Mayday calls, the same 100 for every model**

| Model | Complete LUNAR report |
|---|---|
| **Seraph 120B** | **100%** |
| Nemotron 3.5 Super VL, untrained | 89% |
| gpt-oss-120b | 85% |
| Nemotron 3.5 Lightning, untrained | 33% |

**Noisy audio.** The same lines spoken by a voice, mixed with sirens and breathing-apparatus alarms, then
transcribed. On radio messages Seraph Flash gets 91.2% of the facts, its untrained base 59.1%.

**In the truck.** Seraph Flash on one RTX PRO 6000 Blackwell, the GPU inside NVIDIA IGX Thor: first word in 0.04 s,
201 tokens per second, a full answer in 0.27 s. Eight messages at once: 0.79 s.

**Where we are weak.** Real radio. On 74 transmissions quoted in NIOSH fatality reports, Seraph Flash gets 54.8% of
the facts. Its untrained base gets 29.0% on the same lines, gpt-5.4-mini 53.2% and the untrained Nemotron 3.5 Super VL
54.4%. Level with the best general models is far from the 99.7% on generated fires: real radio is messier than our
generator, and it is the next thing to train on.

The page: [mayday-xi.vercel.app/bench](https://mayday-xi.vercel.app/bench). How to rerun it: [`bench/README.md`](bench/README.md).

## What is live and what is recorded

Every screen says EXERCISE. This is what that covers.

| Live today | Recorded or simulated in the demo |
|---|---|
| The four model jobs on the Board, on every replay and on every line you type | Tag positions. The demo has no hardware in a building |
| The fallback to Nemotron on Token Factory when a Seraph endpoint is silent | The residents' answers, as text |
| The checks in code between a model and the screen | Seraph's questions on the phone |
| The building: a real IFC model, with its rooms, doors and stair | The proposals for the ladder, the hazard read-out and the way out |
| The bench numbers | The guide lookup on the hazard card |

The route is computed by code on the building's own plan, ahead of time. Nothing is stored: a reload starts the
exercise again. Built to run in the truck; it does not run in one yet.

## Responsible design

- **Command decides.** Every order waits for Confirm or Reject. Nothing goes on the radio before it.
- **Code computes positions and routes.** A model never guesses where someone is.
- **Every fact names its source:** per call, per tag, per Engine 2.
- **A wrong answer is visible.** Each model-made event carries the model that made it and its time, and Command can reject it.
- **We publish where the model is weak.** See the real-radio numbers above.

## Run it

```bash
cd app
npm install
npm run dev
```

Open `http://localhost:3000/board`. With no keys the Board plays the recording. To switch the models on, set four
environment variables on the server:

| Variable | What it is |
|---|---|
| `MAYDAY_SERVE_TOKEN` | The token for our two Seraph endpoints |
| `SERAPH_FLASH_URL` | Seraph Flash, an OpenAI-compatible address ending in `/v1` |
| `SERAPH_120B_URL` | Seraph 120B, the same |
| `NEBIUS_API_KEY` | Nebius Token Factory, for the backup |

More in [`app/README.md`](app/README.md).

## What is in this repository

| Folder | What it holds |
|---|---|
| [`app/`](app) | The product: every screen, the event list, the live path to the models (Next.js) |
| [`bench/`](bench) | Fireground Bench: the test sets, the scorer and its tests, the runner, every model's raw answers |
| [`data/`](data) | The fire generator, the rules, the five prompts, the test files |
| [`building/`](building) | The TU Wien building, extracted from its IFC model: floors, flats, doors, stair, route map |
| [`deck/`](deck) | The pitch deck as a web page |

## Credits

- Building model: TU Wien, CC BY 4.0.
- Real radio lines: NIOSH Fire Fighter Fatality Investigation reports, US government work, public domain.
- Base models: NVIDIA Nemotron 3.5 Lightning and Nemotron 3.5 Super VL. Speech-to-text in the noisy set: NVIDIA Parakeet.
- Baselines and live backup: Nebius Token Factory.
