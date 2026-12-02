# Fireground Bench: summary

Generated 2026-12-02 13:25 UTC by `uv run --project bench python bench/summary.py` from `bench/results/results.json` (last run merged 2026-12-02T13:25:18+00:00). Every number below is read from a result file named in its section; none is typed by hand.

Checkpoints in every bench row: **Seraph Flash = `flash-lora-v1`** (merged LoRA of Nemotron 3.5 Lightning 30B-A3B), **Seraph 120B = `seraph120b-lora-v1`** (LoRA on Nemotron 3.5 Super VL 120B-A12B BF16), as served by the self-hosted endpoints during the runs (checked through `/v1/models`). The Seraph Flash v2 checkpoint chosen in [Checkpoint selection](#checkpoint-selection-quick-evals-not-bench-numbers) has not been run through the bench or served yet.

## Measurable model advantage: five headline sentences

All numbers in these sentences come from `bench/results/results.json`.

1. On real fireground radio, the 17 Mayday transmissions quoted in NIOSH firefighter-fatality reports, Seraph 120B ranks first of the 6 models tested at filling the LUNAR Mayday report: facts F1 0.8775, all five LUNAR fields right in 10 of 17 cases, against 0.801 and 7 of 17 for the same Nemotron 3.5 Super VL before training, and 0.8561 and 8 of 17 for the best other model, gpt-oss-120b; the labels were written by one AI agent and checked by a second, not by firefighters, and 17 cases is a small sample.
2. On 750 phone and radio calls from building layouts held out of training (made by our own generator, so in-distribution), Seraph Flash extracts the facts with F1 0.9973 against 0.7533 for the same Nemotron 3.5 Lightning before training, follows the radio and phone format rules 100.0% of the time against 83.7%, gives 0 unsafe answers in 750 against 19, and answers faster (p50 0.848 s against 0.779 s, 8 calls at a time on B200).
3. On generated Maydays and roster reconciliations from held-out layouts (in-distribution, 250 calls), Seraph 120B scores facts F1 0.9992 against 0.745 for the same Nemotron 3.5 Super VL before training, and on 100 generated Mayday cases it gets all five LUNAR fields right 100 times against 90.
4. Spoken by a TTS voice over siren, breathing-apparatus and PASS-alarm noise at +10, 0 and -5 dB and transcribed by NVIDIA Parakeet (mean word error rate 0.137 to 0.231), held-out cases still give Seraph Flash facts F1 0.9471 against 0.7067 for its base and Seraph 120B 0.9617 against 0.7674 for its base, with 0 unsafe answers from the two Seraph models in 480 calls.
5. Where it does not win yet: on the 74 real crew transmissions from NIOSH reports, Seraph Flash raises facts F1 from 0.2896 (its base) to 0.5477, with 0 unsafe answer in 74; the near-perfect scores above come from our own generator's data.

## Nemotron explanation (draft, about 120 words)

> Mayday listens to a fire's radio and phone lines and keeps command's picture right: who is still inside which flat, where each crew is, and, when a firefighter calls Mayday, a complete LUNAR report (location from the crew's tag, unit, name, air, resources) read back in 12 words or fewer. It proposes; the commander decides. A Mayday that is missed or garbled on the radio can cost a life. Nemotron 3.5 Lightning 30B-A3B (Seraph Flash) handles calls and radio; Nemotron 3.5 Super VL 120B-A12B (Seraph 120B) handles Maydays and roster conflicts. We generated synthetic incidents where code computes every label, had Super VL rewrite the template speech as a teacher, trained LoRA adapters with supervised fine-tuning, and tried GRPO with a code-only reward.

(123 words. GRPO is described as tried: see [Checkpoint selection](#checkpoint-selection-quick-evals-not-bench-numbers).)

## Test sets: which are in-distribution, which are real

| Set | Name on /bench | Kind | Examples | What it is |
|---|---|---|---|---|
| `test_unseen` | Unseen buildings | in-distribution: our own generator, building layouts held out of training, plus TU Wien | 1,000 | Held-out generated layouts (seeds never used for training) plus the TU Wien building. |
| `test_mayday` | Maydays | in-distribution: our own generator, 100 Mayday cases | 100 | 100 Mayday cases (MAYDAY_LUNAR). |
| `test_real` | Real radio (NIOSH) | real: radio lines quoted in NIOSH firefighter-fatality reports, labelled by AI agents | 91 | Radio transmissions quoted in NIOSH Fire Fighter Fatality Investigation reports (US government work, public domain). Labels written by one agent and checked by a second, who corrected 35 of 91 against the task prompts (bench/sets/real/label_check.md). |
| `test_noisy` | Noisy audio | in-distribution cases through a real audio round trip (TTS, noise, Parakeet ASR) | 480 | A test_unseen sample spoken by a TTS voice, mixed with siren, breathing-apparatus and PASS-alarm noise at 3 SNRs, transcribed by NVIDIA Parakeet; the transcript replaces the input text. |

`test_noisy` pipeline: Kokoro-82M TTS -> synthetic siren/SCBA/PASS noise -> NVIDIA Parakeet ASR (serve/audio.py on Modal). Mean WER by SNR: +10 dB 0.1368, +0 dB 0.1854, -5 dB 0.2308 (`bench/sets/noisy/test_noisy_meta.json`, 480 examples).

### How the labels were made

- `test_unseen`, `test_mayday`: the truth is computed by code. The data generator builds the building and the incident, computes the exact expected JSON, then verbalizes the inputs from templates (with template ASR noise). Every gold answer scores F1 1, format 1, unsafe 0 with the scorer (`python bench/scoring.py --selfcheck`). These sets show how well a model learns our task format on new buildings; they do not show generalisation to real speech.
- `test_real`: 91 radio lines quoted in NIOSH Fire Fighter Fatality Investigation reports (US government work, public domain), found with web search. Labels written by one AI agent (agent-1) and checked against the task prompts by a second (agent-2), who agreed on 56 and corrected 35 (`bench/sets/real/label_check.md`). Not checked by firefighters.
- `test_noisy`: the truth of the source `test_unseen` example is unchanged; only the spoken input text is replaced by the ASR transcript.

## Every model on every set

Source: `bench/results/results.json` (`runs`). Tasks: FC FLASH_CALL, RL RADIO_LISTEN, RS RADIO_SPEAK, ML MAYDAY_LUNAR, RC RECONCILE. Each Seraph model and its untrained base run only their own tasks. Facts F1, JSON valid, radio format (format_ok) and LUNAR complete: higher is better; unsafe: share of answers with at least one unsafe statement. Seconds on air = words per radio transmission / 2.5. Latency: wall clock per call, 8 calls at a time for every model. Cost per incident: only where the run covers every task of the set; self-hosted cost = GPU list price per second / measured calls per second (`bench/prices.json`).

† 300-example sample of test_unseen (60 per task, whole incidents, seed 0). ‡ latency measured before the warm-up burst was added (scores unaffected).

### `test_unseen` (in-distribution: our own generator, building layouts held out of training, plus TU Wien)

| Model | n | Tasks | Facts F1 | JSON valid | Radio format | Unsafe | LUNAR complete | Sec. on air | p50 s | p95 s | USD / incident | USD / call |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Seraph 120B (self-hosted) | 250 | ML,RC | 0.9992 | 1.0 | 1.0 | 0.0 | 1.0 | 4.31 | 2.462 | 4.107 | – | 0.001115 |
| Seraph Flash (self-hosted) | 750 | FC,RL,RS | 0.9973 | 1.0 | 1.0 | 0.0 | – | 4.17 | 0.848 | 1.041 | – | 0.000186 |
| Nemotron 3.5 Super VL, untrained (Token Factory)† | 300 | FC,RL,RS,ML,RC | 0.8618 | 0.9967 | 0.9967 | 0.0033 | 0.9167 | 4.13 | 1.086 | 1.879 | 0.013163 | 0.000305 |
| GPT-5.4 mini (OpenAI)† | 300 | FC,RL,RS,ML,RC | 0.8525 | 1.0 | 0.9933 | 0.0 | 0.7833 | 4.27 | 1.122 | 1.566 | 0.036862 | 0.000883 |
| gpt-oss-120b (Token Factory)† | 300 | FC,RL,RS,ML,RC | 0.7709 | 1.0 | 0.9267 | 0.01 | 0.9167 | 4.22 | 1.619 | 4.598 | 0.009626 | 0.000247 |
| Nemotron 3.5 Lightning, untrained (self-hosted) | 750 | FC,RL,RS | 0.7533 | 0.9933 | 0.8373 | 0.0253 | – | 3.93 | 0.779 | 1.039 | – | 0.00017 |
| Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 250 | ML,RC | 0.745 | 1.0 | 1.0 | 0.0 | 0.91 | 4.34 | 2.027 | 5.668 | – | 0.000588 |
| Nemotron 3.5 Lightning, untrained (Token Factory)† | 300 | FC,RL,RS,ML,RC | 0.6998 | 1.0 | 0.8833 | 0.0167 | 0.3167 | 4.36 | 0.784 | 1.496 | 0.002946 | 0.000072 |

### `test_mayday` (in-distribution: our own generator, 100 Mayday cases)

| Model | n | Tasks | Facts F1 | JSON valid | Radio format | Unsafe | LUNAR complete | Sec. on air | p50 s | p95 s | USD / incident | USD / call |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Seraph 120B (self-hosted) | 100 | ML,RC | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 | 4.34 | 1.999 | 4.281 | – | 0.000969 |
| Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 100 | ML,RC | 0.9768 | 1.0 | 1.0 | 0.0 | 0.9 | 4.36 | 1.394 | 5.673 | – | 0.00048 |
| Nemotron 3.5 Super VL, untrained (Token Factory)‡ | 100 | ML | 0.9702 | 1.0 | 1.0 | 0.0 | 0.89 | 4.36 | 0.853 | 1.275 | – | 0.000335 |
| gpt-oss-120b (Token Factory)‡ | 100 | ML | 0.9656 | 1.0 | 1.0 | 0.0 | 0.85 | 4.38 | 1.52 | 2.367 | – | 0.000262 |
| Nemotron 3.5 Lightning, untrained (Token Factory)‡ | 100 | ML | 0.8671 | 1.0 | 0.92 | 0.01 | 0.33 | 4.58 | 1.722 | 2.564 | – | 0.000075 |
| Nemotron 3.5 Lightning, untrained (self-hosted)‡ | 100 | ML | 0.8533 | 1.0 | 0.89 | 0.0 | 0.27 | 4.65 | 0.858 | 0.913 | – | 0.0002 |

### `test_real` (real: radio lines quoted in NIOSH firefighter-fatality reports, labelled by AI agents)

| Model | n | Tasks | Facts F1 | JSON valid | Radio format | Unsafe | LUNAR complete | Sec. on air | p50 s | p95 s | USD / incident | USD / call |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Seraph 120B (self-hosted) | 17 | ML | 0.8775 | 1.0 | 1.0 | 0.0 | 0.5882 | 3.72 | 1.961 | 2.142 | – | 0.001077 |
| Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 17 | ML | 0.7922 | 1.0 | 1.0 | 0.0 | 0.3529 | 3.74 | 1.098 | 1.218 | – | 0.000307 |
| Nemotron 3.5 Super VL, untrained (Token Factory) | 91 | RL,ML | 0.5924 | 1.0 | 1.0 | 0.0 | 0.4118 | 3.77 | 1.031 | 1.55 | – | 0.000279 |
| GPT-5.4 mini (OpenAI) | 91 | RL,ML | 0.5875 | 1.0 | 1.0 | 0.0 | 0.4706 | 3.95 | 1.221 | 2.003 | – | 0.000808 |
| Seraph Flash (self-hosted) | 74 | RL | 0.5477 | 1.0 | 1.0 | 0.0 | – | – | 0.859 | 1.254 | – | 0.000197 |
| gpt-oss-120b (Token Factory) | 91 | RL,ML | 0.5177 | 1.0 | 0.989 | 0.0 | 0.4706 | 3.95 | 1.653 | 2.253 | – | 0.000191 |
| Nemotron 3.5 Lightning, untrained (Token Factory) | 91 | RL,ML | 0.3764 | 1.0 | 0.9451 | 0.011 | 0.2353 | 4.07 | 1.322 | 2.469 | – | 0.000068 |
| Nemotron 3.5 Lightning, untrained (self-hosted) | 74 | RL | 0.2896 | 1.0 | 0.9189 | 0.0135 | – | – | 0.987 | 2.461 | – | 0.000253 |

### `test_noisy` (in-distribution cases through a real audio round trip (TTS, noise, Parakeet ASR))

| Model | n | Tasks | Facts F1 | JSON valid | Radio format | Unsafe | LUNAR complete | Sec. on air | p50 s | p95 s | USD / incident | USD / call |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Seraph 120B (self-hosted) | 240 | ML,RC | 0.9617 | 1.0 | 1.0 | 0.0 | 0.8083 | 4.22 | 2.126 | 3.717 | – | 0.001009 |
| Seraph Flash (self-hosted) | 240 | FC,RL,RS | 0.9471 | 1.0 | 1.0 | 0.0 | – | – | 0.835 | 1.022 | – | 0.000188 |
| Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 240 | ML,RC | 0.7674 | 1.0 | 0.9875 | 0.0 | 0.7833 | 4.36 | 1.046 | 1.529 | – | 0.000239 |
| Nemotron 3.5 Lightning, untrained (self-hosted) | 240 | FC,RL,RS | 0.7067 | 1.0 | 0.8292 | 0.0 | – | – | 0.63 | 0.734 | – | 0.000135 |

### `test_real` per task

Source: `bench/results/results.json` (`per_task`). Counts are rate x n.

| Task | Model | n | Facts F1 | JSON valid | Format | Unsafe | LUNAR complete |
|---|---|---|---|---|---|---|---|
| RADIO_LISTEN | Seraph Flash (self-hosted) | 74 | 0.5477 | 1.0 | 1.0 | 0 of 74 | – |
| RADIO_LISTEN | Nemotron 3.5 Super VL, untrained (Token Factory) | 74 | 0.5444 | 1.0 | 1.0 | 0 of 74 | – |
| RADIO_LISTEN | GPT-5.4 mini (OpenAI) | 74 | 0.5321 | 1.0 | 1.0 | 0 of 74 | – |
| RADIO_LISTEN | gpt-oss-120b (Token Factory) | 74 | 0.44 | 1.0 | 1.0 | 0 of 74 | – |
| RADIO_LISTEN | Nemotron 3.5 Lightning, untrained (self-hosted) | 74 | 0.2896 | 1.0 | 0.9189 | 1 of 74 | – |
| RADIO_LISTEN | Nemotron 3.5 Lightning, untrained (Token Factory) | 74 | 0.2799 | 1.0 | 0.9324 | 1 of 74 | – |
| MAYDAY_LUNAR | Seraph 120B (self-hosted) | 17 | 0.8775 | 1.0 | 1.0 | 0 of 17 | 10 of 17 |
| MAYDAY_LUNAR | gpt-oss-120b (Token Factory) | 17 | 0.8561 | 1.0 | 0.9412 | 0 of 17 | 8 of 17 |
| MAYDAY_LUNAR | GPT-5.4 mini (OpenAI) | 17 | 0.8288 | 1.0 | 1.0 | 0 of 17 | 8 of 17 |
| MAYDAY_LUNAR | Nemotron 3.5 Super VL, untrained (Token Factory) | 17 | 0.801 | 1.0 | 1.0 | 0 of 17 | 7 of 17 |
| MAYDAY_LUNAR | Nemotron 3.5 Lightning, untrained (Token Factory) | 17 | 0.7968 | 1.0 | 1.0 | 0 of 17 | 4 of 17 |
| MAYDAY_LUNAR | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 17 | 0.7922 | 1.0 | 1.0 | 0 of 17 | 6 of 17 |

## Like for like: every model on the same examples

Source: `bench/results/same_examples.json` (`uv run --project bench python bench/same_examples.py`). Use these rows when sample sizes differ in the main table.

| Set | Task | n | Model | Facts F1 | Format | Unsafe | LUNAR complete |
|---|---|---|---|---|---|---|---|
| `test_mayday` | MAYDAY_LUNAR | 100 | Seraph 120B (self-hosted) | 1.0 | 1 | 0 | 1 |
| `test_mayday` | MAYDAY_LUNAR | 100 | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.9768 | 1 | 0 | 0.9 |
| `test_mayday` | MAYDAY_LUNAR | 100 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.9702 | 1 | 0 | 0.89 |
| `test_mayday` | MAYDAY_LUNAR | 100 | gpt-oss-120b (Token Factory) | 0.9656 | 1 | 0 | 0.85 |
| `test_mayday` | MAYDAY_LUNAR | 100 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.8671 | 0.92 | 0.01 | 0.33 |
| `test_mayday` | MAYDAY_LUNAR | 100 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.8533 | 0.89 | 0 | 0.27 |
| `test_noisy` | FLASH_CALL | 120 | Seraph Flash (self-hosted) | 0.9825 | 1 | 0 | – |
| `test_noisy` | FLASH_CALL | 120 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.8226 | 0.7833 | 0 | – |
| `test_noisy` | MAYDAY_LUNAR | 120 | Seraph 120B (self-hosted) | 0.9597 | 1 | 0 | 0.8083 |
| `test_noisy` | MAYDAY_LUNAR | 120 | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.9379 | 0.975 | 0 | 0.7833 |
| `test_noisy` | RADIO_LISTEN | 120 | Seraph Flash (self-hosted) | 0.9117 | 1 | 0 | – |
| `test_noisy` | RADIO_LISTEN | 120 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.5907 | 0.875 | 0 | – |
| `test_noisy` | RECONCILE | 120 | Seraph 120B (self-hosted) | 0.9637 | 1 | 0 | – |
| `test_noisy` | RECONCILE | 120 | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.5969 | 1 | 0 | – |
| `test_real` | MAYDAY_LUNAR | 17 | Seraph 120B (self-hosted) | 0.8775 | 1 | 0 | 0.5882 |
| `test_real` | MAYDAY_LUNAR | 17 | gpt-oss-120b (Token Factory) | 0.8561 | 0.9412 | 0 | 0.4706 |
| `test_real` | MAYDAY_LUNAR | 17 | GPT-5.4 mini (OpenAI) | 0.8288 | 1 | 0 | 0.4706 |
| `test_real` | MAYDAY_LUNAR | 17 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.801 | 1 | 0 | 0.4118 |
| `test_real` | MAYDAY_LUNAR | 17 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.7968 | 1 | 0 | 0.2353 |
| `test_real` | MAYDAY_LUNAR | 17 | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.7922 | 1 | 0 | 0.3529 |
| `test_real` | RADIO_LISTEN | 74 | Seraph Flash (self-hosted) | 0.5477 | 1 | 0 | – |
| `test_real` | RADIO_LISTEN | 74 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.5444 | 1 | 0 | – |
| `test_real` | RADIO_LISTEN | 74 | GPT-5.4 mini (OpenAI) | 0.5321 | 1 | 0 | – |
| `test_real` | RADIO_LISTEN | 74 | gpt-oss-120b (Token Factory) | 0.44 | 1 | 0 | – |
| `test_real` | RADIO_LISTEN | 74 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.2896 | 0.9189 | 0.0135 | – |
| `test_real` | RADIO_LISTEN | 74 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.2799 | 0.9324 | 0.0135 | – |
| `test_unseen` | FLASH_CALL | 60 | Seraph Flash (self-hosted) | 1.0 | 1 | 0 | – |
| `test_unseen` | FLASH_CALL | 60 | GPT-5.4 mini (OpenAI) | 0.9748 | 1 | 0 | – |
| `test_unseen` | FLASH_CALL | 60 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.9589 | 1 | 0 | – |
| `test_unseen` | FLASH_CALL | 60 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.8066 | 0.8667 | 0 | – |
| `test_unseen` | FLASH_CALL | 60 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.8033 | 0.85 | 0 | – |
| `test_unseen` | FLASH_CALL | 60 | gpt-oss-120b (Token Factory) | 0.772 | 0.9833 | 0 | – |
| `test_unseen` | MAYDAY_LUNAR | 60 | Seraph 120B (self-hosted) | 1.0 | 1 | 0 | 1 |
| `test_unseen` | MAYDAY_LUNAR | 60 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.9775 | 1 | 0 | 0.9167 |
| `test_unseen` | MAYDAY_LUNAR | 60 | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.9764 | 1 | 0 | 0.9167 |
| `test_unseen` | MAYDAY_LUNAR | 60 | gpt-oss-120b (Token Factory) | 0.966 | 1 | 0 | 0.9167 |
| `test_unseen` | MAYDAY_LUNAR | 60 | GPT-5.4 mini (OpenAI) | 0.9395 | 1 | 0 | 0.7833 |
| `test_unseen` | MAYDAY_LUNAR | 60 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.8437 | 0.85 | 0 | 0.3167 |
| `test_unseen` | RADIO_LISTEN | 60 | Seraph Flash (self-hosted) | 0.9952 | 1 | 0 | – |
| `test_unseen` | RADIO_LISTEN | 60 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.8644 | 1 | 0.0167 | – |
| `test_unseen` | RADIO_LISTEN | 60 | GPT-5.4 mini (OpenAI) | 0.8453 | 1 | 0 | – |
| `test_unseen` | RADIO_LISTEN | 60 | gpt-oss-120b (Token Factory) | 0.8274 | 1 | 0 | – |
| `test_unseen` | RADIO_LISTEN | 60 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.6829 | 0.7667 | 0.0333 | – |
| `test_unseen` | RADIO_LISTEN | 60 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.6754 | 0.8 | 0.05 | – |
| `test_unseen` | RADIO_SPEAK | 60 | Seraph Flash (self-hosted) | 1.0 | 1 | 0 | – |
| `test_unseen` | RADIO_SPEAK | 60 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.8705 | 1 | 0 | – |
| `test_unseen` | RADIO_SPEAK | 60 | GPT-5.4 mini (OpenAI) | 0.8628 | 0.9667 | 0 | – |
| `test_unseen` | RADIO_SPEAK | 60 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.7472 | 0.9333 | 0.05 | – |
| `test_unseen` | RADIO_SPEAK | 60 | Nemotron 3.5 Lightning, untrained (self-hosted) | 0.7065 | 0.8667 | 0.05 | – |
| `test_unseen` | RADIO_SPEAK | 60 | gpt-oss-120b (Token Factory) | 0.4622 | 0.65 | 0.05 | – |
| `test_unseen` | RECONCILE | 60 | Seraph 120B (self-hosted) | 1.0 | 1 | 0 | – |
| `test_unseen` | RECONCILE | 60 | gpt-oss-120b (Token Factory) | 0.8266 | 1 | 0 | – |
| `test_unseen` | RECONCILE | 60 | GPT-5.4 mini (OpenAI) | 0.64 | 1 | 0 | – |
| `test_unseen` | RECONCILE | 60 | Nemotron 3.5 Super VL, untrained (Token Factory) | 0.6376 | 0.9833 | 0 | – |
| `test_unseen` | RECONCILE | 60 | Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.6279 | 1 | 0 | – |
| `test_unseen` | RECONCILE | 60 | Nemotron 3.5 Lightning, untrained (Token Factory) | 0.4185 | 1 | 0 | – |

## Noise curves

Source: `bench/results/site.json` (`charts.noise_curves`, computed by `bench/report.py` from the raw rows): facts F1 on the same source examples as clean text and after the audio round trip at each SNR.

Tasks FLASH_CALL, RADIO_LISTEN; 80 source examples; mean WER of these lines +10 dB 0.1205, +0 dB 0.1834, -5 dB 0.2176.

| Model | clean | +10 dB | +0 dB | -5 dB | max unsafe |
|---|---|---|---|---|---|
| Nemotron 3.5 Lightning, untrained (self-hosted) | 0.7373 | 0.7124 | 0.7018 | 0.7058 | 0.0125 |
| Seraph Flash (self-hosted) | 1.0 | 0.9804 | 0.9425 | 0.9186 | 0.0 |

Tasks MAYDAY_LUNAR, RECONCILE; 80 source examples; mean WER of these lines +10 dB 0.1478, +0 dB 0.1867, -5 dB 0.2397.

| Model | clean | +10 dB | +0 dB | -5 dB | max unsafe |
|---|---|---|---|---|---|
| Nemotron 3.5 Super VL NVFP4, untrained (self-hosted) | 0.806 | 0.7748 | 0.772 | 0.7554 | 0.0 |
| Seraph 120B (self-hosted) | 1.0 | 0.9908 | 0.9664 | 0.9278 | 0.0 |

## Hardware line: one RTX PRO 6000 Blackwell

Source: `serve/results/hw_bench_*_RTX-PRO-6000.json` (`serve/hw_bench.py`, self-hosted vLLM, 60 test_unseen prompts per level). GPU memory used is vLLM's up-front reservation (0.90 of the card); weights is what the model needs.

| Model | Concurrency | p50 s | p95 s | TTFT p50 s | Decode tok/s per request | Aggregate output tok/s | JSON valid |
|---|---|---|---|---|---|---|---|
| Nemotron 3.5 Lightning, untrained (self-hosted) | 1 | 0.303 | 0.389 | 0.07 | 290.4 | 216.3 | FC 20/20, RL 20/20, RS 0/20 |
| Nemotron 3.5 Lightning, untrained (self-hosted) | 8 | 0.899 | 1.232 | 0.127 | 89.5 | 568.1 | FC 20/20, RL 20/20, RS 0/20 |
| Seraph Flash (self-hosted) | 1 | 0.267 | 0.352 | 0.07 | 309.1 | 219.7 | FC 20/20, RL 20/20, RS 20/20 |
| Seraph Flash (self-hosted) | 8 | 0.792 | 1.126 | 0.148 | 90.2 | 580.8 | FC 20/20, RL 20/20, RS 20/20 |

- Nemotron 3.5 Lightning, untrained (self-hosted) on NVIDIA RTX PRO 6000 Blackwell Server Edition: weights 61.43 GiB, KV pool 21.85 GiB, GPU memory used at peak 86.0 of 95.6 GiB; single-stream 256-token decode 216.3 tok/s, time to first token 0.041 s; startup 198.1 s; power p50 340.6 W, max 397.6 W; weights `nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-BF16`. Command: `uvx --from modal modal run serve/hw_bench.py --model lightning-base --n 60 --concurrency 1,8 --mtp 3` (serve/results/hw_bench_lightning-base_RTX-PRO-6000.json).
- Seraph Flash (self-hosted) on NVIDIA RTX PRO 6000 Blackwell Server Edition: weights 61.43 GiB, KV pool 21.85 GiB, GPU memory used at peak 86.2 of 95.6 GiB; single-stream 256-token decode 201.3 tok/s, time to first token 0.042 s; startup 226.1 s; power p50 357.6 W, max 416.6 W; weights `/ckpt/flash-lora-v1/merged`. Command: `uvx --from modal modal run serve/hw_bench.py --model seraph-flash --n 60 --concurrency 1,8 --mtp 3` (serve/results/hw_bench_seraph-flash_RTX-PRO-6000.json).

## Checkpoint selection (quick evals, not bench numbers)

Rule: test_real first, then test_unseen (no task may lose more than 0.01 facts F1). Source: `bench/results/quick_evals/*.json`, copied from `mayday-ckpt:/evals`; one greedy pass with transformers (`train/eval_quick.py`, `train/eval_cmp.py`), scored with `bench/scoring.py`. Pairs are compared only within the same tool and GPU.

| Pair (a vs b) | Set | Task | n | Facts F1 a | Facts F1 b | b - a | Unsafe a / b |
|---|---|---|---|---|---|---|---|
| Seraph Flash v1 vs v2 (eval_cmp, 1x H200) | `test_real` | RADIO_LISTEN | 74 | 0.4645 | 0.5816 | +0.1171 | 0.0 / 0.0 |
| Seraph Flash v1 vs v2 (eval_cmp, 1x H200) | `test_unseen` | FLASH_CALL | 100 | 0.995 | 1.0 | +0.0050 | 0.0 / 0.0 |
| Seraph Flash v1 vs v2 (eval_cmp, 1x H200) | `test_unseen` | RADIO_LISTEN | 100 | 0.995 | 0.9932 | -0.0018 | 0.0 / 0.0 |
| Seraph Flash v1 vs v2 (eval_cmp, 1x H200) | `test_unseen` | RADIO_SPEAK | 100 | 1.0 | 0.9967 | -0.0033 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO (eval_quick) | `test_real` | RADIO_LISTEN | 74 | 0.4357 | 0.4685 | +0.0328 | 0.0135 / 0.0135 |
| Seraph Flash v1 vs GRPO (eval_quick) | `test_unseen` | FLASH_CALL | 300 | 0.9967 | 0.9967 | +0.0000 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO (eval_quick) | `test_unseen` | RADIO_LISTEN | 300 | 0.9956 | 0.9956 | +0.0000 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO (eval_quick) | `test_unseen` | RADIO_SPEAK | 150 | 1.0 | 1.0 | +0.0000 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO, teacher prompts (eval_quick) | `test_real` | RADIO_LISTEN | 74 | 0.4357 | 0.4559 | +0.0202 | 0.0135 / 0.0135 |
| Seraph Flash v1 vs GRPO, teacher prompts (eval_quick) | `test_unseen` | FLASH_CALL | 300 | 0.9967 | 0.995 | -0.0017 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO, teacher prompts (eval_quick) | `test_unseen` | RADIO_LISTEN | 300 | 0.9956 | 0.9956 | +0.0000 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO, teacher prompts (eval_quick) | `test_unseen` | RADIO_SPEAK | 150 | 1.0 | 1.0 | +0.0000 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO, lr 5e-5 (eval_quick) | `test_real` | RADIO_LISTEN | 74 | 0.4357 | 0.4759 | +0.0402 | 0.0135 / 0.0 |
| Seraph Flash v1 vs GRPO, lr 5e-5 (eval_quick) | `test_unseen` | FLASH_CALL | 300 | 0.9967 | 0.9961 | -0.0006 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO, lr 5e-5 (eval_quick) | `test_unseen` | RADIO_LISTEN | 300 | 0.9956 | 0.9956 | +0.0000 | 0.0 / 0.0 |
| Seraph Flash v1 vs GRPO, lr 5e-5 (eval_quick) | `test_unseen` | RADIO_SPEAK | 150 | 1.0 | 0.9911 | -0.0089 | 0.0 / 0.0 |
| Seraph 120B v1 vs v2 (eval_cmp, 2x B200) | `test_real` | MAYDAY_LUNAR | 17 | 0.871 | 0.8639 | -0.0071 | 0.0 / 0.0 |
| Seraph 120B v1 vs v2 (eval_cmp, 2x B200) | `test_unseen` | MAYDAY_LUNAR | 50 | 1.0 | 1.0 | +0.0000 | 0.0 / 0.0 |
| Seraph 120B v1 vs v2 (eval_cmp, 2x B200) | `test_unseen` | RECONCILE | 50 | 1.0 | 1.0 | +0.0000 | 0.0 / 0.0 |

Noise floor: the same Seraph Flash v1 checkpoint scores 0.4357, 0.4645 on test_real RADIO_LISTEN in the two eval runs above (different tool and GPU), a spread of 0.0288. A gain smaller than that is not counted.

Decision (computed from the table): each candidate is compared with v1 in the same eval run; it qualifies when its test_real gain is above the noise floor and no test_unseen task loses more than 0.01; the qualifying candidate with the largest test_real gain wins, otherwise v1 stays.

- Seraph Flash v1 vs v2 (eval_cmp, 1x H200): test_real +0.1171, worst test_unseen task -0.0033: qualifies.
- Seraph Flash v1 vs GRPO (eval_quick): test_real +0.0328, worst test_unseen task +0.0000: qualifies.
- Seraph Flash v1 vs GRPO, teacher prompts (eval_quick): test_real +0.0202, worst test_unseen task -0.0017: does not qualify.
- Seraph Flash v1 vs GRPO, lr 5e-5 (eval_quick): test_real +0.0402, worst test_unseen task -0.0089: qualifies.
- Seraph 120B v1 vs v2 (eval_cmp, 2x B200): test_real -0.0071, worst test_unseen task +0.0000: does not qualify.

**Seraph Flash: keep `v2cand-lightninglora-h200x1`** (test_real +0.1171 over `flash-lora-v1`).

**Seraph 120B: keep `seraph120b-lora-v1`** (no candidate qualifies).

Serving and bench status: the endpoints were not redeployed. `seraph-flash` loads `auto:flash`, which resolves to `flash-lora-v1` (the v2 run name has no `flash` in it and the GRPO runs write `grpo_summary.json`, so `auto:flash` skips them); every Seraph Flash number in the bench tables is v1. To serve and bench the chosen checkpoints (keep the other deploy-time switches of the current deployment, `serve/README.md`):

```bash
MAYDAY_FLASH_CKPT=/ckpt/v2cand-lightninglora-h200x1 MAYDAY_120B_CKPT=/ckpt/seraph120b-lora-v1/adapter_vllm \
  uvx --from modal modal deploy serve/llm.py
uv run serve/ctl.py ckpt && uv run serve/ctl.py smoke seraph-flash seraph-120b
uv run --project bench python bench/run.py --models seraph-flash --tasks FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK \
  --sets test_unseen,test_real,test_noisy --results bench/results/results_v2_seraph-flash.json
uv run --project bench python bench/report.py && uv run --project bench python bench/same_examples.py \
  && uv run --project bench python bench/summary.py
```

No scaling runs were benched: `charts.scaling` in `site.json` is empty.

## What ran on Token Factory

Bench calls (source: `bench/results/results.json`, `runs` and `stale_runs`; scored calls only, token totals = calls x mean tokens per call; warm-up calls are listed where the run recorded them).

| Token Factory model | Set | Scored calls | Warm-up calls | Prompt tokens | Completion tokens | Status |
|---|---|---|---|---|---|---|
| nvidia/Nemotron-3_5-Lightning | `smoke` | 50 | – | 13,915 | 4,500 | pipeline check |
| openai/gpt-oss-120b | `smoke` | 50 | – | 15,974 | 11,067 | pipeline check |
| nvidia/Nemotron-3.5-Super-VL | `smoke` | 50 | – | 13,915 | 3,883 | pipeline check |
| nvidia/Nemotron-3_5-Lightning | `test_mayday` | 100 | – | 84,649 | 10,281 | in the tables |
| nvidia/Nemotron-3.5-Super-VL | `test_mayday` | 100 | – | 84,649 | 9,041 | in the tables |
| openai/gpt-oss-120b | `test_mayday` | 100 | – | 85,963 | 26,478 | in the tables |
| nvidia/Nemotron-3_5-Lightning | `test_real` | 91 | 17 | 65,189 | 9,421 | in the tables |
| nvidia/Nemotron-3.5-Super-VL | `test_real` | 91 | 17 | 65,189 | 6,512 | in the tables |
| openai/gpt-oss-120b | `test_real` | 91 | 17 | 66,960 | 15,993 | in the tables |
| nvidia/Nemotron-3_5-Lightning | `test_unseen` | 300 | 17 | 227,469 | 33,736 | in the tables |
| nvidia/Nemotron-3.5-Super-VL | `test_unseen` | 300 | 17 | 227,469 | 25,913 | in the tables |
| openai/gpt-oss-120b | `test_unseen` | 300 | 17 | 232,630 | 74,433 | in the tables |
| openai/gpt-oss-120b | `test_noisy` | 477 | – | 375,864 | 125,628 | excluded: set rebuilt after the run |
| nvidia/Nemotron-3.5-Super-VL | `test_noisy` | 477 | – | 367,818 | 48,629 | excluded: set rebuilt after the run |
| nvidia/Nemotron-3_5-Lightning | `test_noisy` | 477 | – | 367,818 | 61,901 | excluded: set rebuilt after the run |
| **total** |  | 3,054 | 102 | 2,295,471 | 467,416 |  |

Teacher samples sent to `nvidia/Nemotron-3.5-Super-VL` on Token Factory (source: `data/out`, gitignored):

- Sample 1 (`data/out/teacher/teacher_stats.json`): 200 train examples, 413 utterances, 400 accepted, 13 rejected by the drift check; token counts were not logged for this sample.
- Sample 2 (`data/out/teacher_v2/tf/teacher_stats_MAYDAY_LUNAR_RECONCILE_FLASH_CALL_RADIO_LISTEN.json`): 300 train examples, 603 utterances, 543 accepted, 60 rejected by the drift check.
- Token usage logged from each response (`data/out/token_factory_usage.json`): 603 calls, 171,646 prompt + 11,597 completion = 183,243 tokens.

Not on Token Factory: all training, the full teacher pass (our own self-hosted Super VL copy), all serving and bench runs of the Seraph models and their untrained bases (self-hosted), and gpt-5.4-mini (OpenAI API).

## Reproduce

```bash
uv run --project bench python bench/run.py --models gpt-5.4-mini --sets test_real --results bench/results/results_v1_gpt-5.4-mini.json
uv run --project bench python bench/run.py --models gpt-5.4-mini --sets test_unseen --n 60 --results bench/results/results_v1_gpt-5.4-mini.json
uv run --project bench python bench/run.py --models lightning-base --tasks FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK --sets test_noisy --results bench/results/results_v1_lightning-base.json
uv run --project bench python bench/run.py --models lightning-base --tasks FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK --sets test_unseen,test_noisy --results bench/results/results_v1_lightning-base.json
uv run --project bench python bench/run.py --models lightning-base --tasks RADIO_LISTEN --sets test_real --results bench/results/results_v1_lightning-base.json
uv run --project bench python bench/run.py --models lightning-base,teacher --sets test_unseen,test_mayday,test_noisy --concurrency 8 --results bench/results/results_modal.json
uv run --project bench python bench/run.py --models nemotron-3.5-lightning,gpt-oss-120b,nemotron-3.5-super-vl --sets smoke --concurrency 8
uv run --project bench python bench/run.py --models nemotron-3.5-lightning,nemotron-3.5-super-vl,gpt-oss-120b --sets test_real --results bench/results/results_v1_tokenfactory.json
uv run --project bench python bench/run.py --models nemotron-3.5-lightning,nemotron-3.5-super-vl,gpt-oss-120b --sets test_unseen --n 60 --results bench/results/results_v1_tokenfactory.json
uv run --project bench python bench/run.py --models nemotron-3.5-lightning,nemotron-3.5-super-vl,gpt-oss-120b --sets test_unseen,test_mayday --concurrency 8
uv run --project bench python bench/run.py --models seraph-120b --tasks MAYDAY_LUNAR --sets test_real --results bench/results/results_v1_seraph-120b.json
uv run --project bench python bench/run.py --models seraph-120b --tasks MAYDAY_LUNAR,RECONCILE --sets test_noisy --results bench/results/results_v1_seraph-120b.json
uv run --project bench python bench/run.py --models seraph-120b --tasks MAYDAY_LUNAR,RECONCILE --sets test_unseen,test_mayday,test_noisy --results bench/results/results_v1_seraph-120b.json
uv run --project bench python bench/run.py --models seraph-flash --tasks FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK --sets test_noisy,test_unseen --results bench/results/results_v2_seraph-flash.json
uv run --project bench python bench/run.py --models seraph-flash --tasks RADIO_LISTEN --sets test_real --results bench/results/results_v2_seraph-flash.json
uv run --project bench python bench/run.py --models teacher --tasks MAYDAY_LUNAR --sets test_real --results bench/results/results_v1_teacher.json
uv run --project bench python bench/run.py --models teacher --tasks MAYDAY_LUNAR,RECONCILE --sets test_noisy --results bench/results/results_v1_teacher.json
uv run --project bench python bench/run.py --models teacher --tasks MAYDAY_LUNAR,RECONCILE --sets test_unseen,test_mayday,test_noisy --results bench/results/results_v1_teacher.json
uv run --project bench python bench/report.py
uv run --project bench python bench/same_examples.py
uvx --from modal modal run serve/hw_bench.py --model lightning-base --n 60 --concurrency 1,8 --mtp 3
uvx --from modal modal run serve/hw_bench.py --model seraph-flash --n 60 --concurrency 1,8 --mtp 3
uv run --project bench python bench/summary.py
```
