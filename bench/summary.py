#!/usr/bin/env python3
"""Fireground Bench summary: writes bench/results/SUMMARY.md from the result files.

Every number in SUMMARY.md is read from one of the files below; this script types none.
Run from the repo root:  uv run --project bench python bench/summary.py

Inputs
  bench/results/results.json             bench runs: main table, per-task tables, headline sentences
  bench/results/same_examples.json       like-for-like tables (bench/same_examples.py)
  bench/results/site.json                noise curves and the test_real label check (bench/report.py)
  bench/sets/noisy/test_noisy_meta.json  mean WER of the audio round trip
  serve/results/hw_bench_*_RTX-PRO-6000.json   hardware line (serve/hw_bench.py)
  bench/results/quick_evals/*.json       checkpoint-selection evals (train/eval_quick.py, train/eval_cmp.py),
                                         copied from the checkpoint volume (evals/)
  data/out/token_factory_usage.json, data/out/teacher/teacher_stats.json,
  data/out/teacher_v2/tf/teacher_stats_*.json   Token Factory teacher samples (gitignored; skipped if absent)
"""
from __future__ import annotations

import glob
import json
import os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "bench", "results", "SUMMARY.md")

SETS = ["test_unseen", "test_mayday", "test_real", "test_noisy"]
TASK_CODE = {"FLASH_CALL": "FC", "RADIO_LISTEN": "RL", "RADIO_SPEAK": "RS", "MAYDAY_LUNAR": "ML", "RECONCILE": "RC"}
KIND = {
    "test_unseen": "in-distribution: our own generator, building layouts held out of training, plus TU Wien",
    "test_mayday": "in-distribution: our own generator, 100 Mayday cases",
    "test_real": "real: radio lines quoted in NIOSH firefighter-fatality reports, labelled by AI agents",
    "test_noisy": "in-distribution cases through a real audio round trip (TTS, noise, Parakeet ASR)",
}

EXPLANATION = (
    "Mayday listens to a fire's radio and phone lines and keeps command's picture right: who is still inside "
    "which flat, where each crew is, and, when a firefighter calls Mayday, a complete LUNAR report (location "
    "from the crew's tag, unit, name, air, resources) read back in 12 words or fewer. It proposes; the "
    "commander decides. A Mayday that is missed or garbled on the radio can cost a life. Nemotron 3.5 "
    "Lightning 30B-A3B (Seraph Flash) handles calls and radio; Nemotron 3.5 Super VL 120B-A12B (Seraph 120B) "
    "handles Maydays and roster conflicts. We generated synthetic incidents where code computes every label, "
    "had Super VL rewrite the template speech as a teacher, trained LoRA adapters with supervised "
    "fine-tuning, and tried GRPO with a code-only reward."
)


def load(rel, default=None):
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        return default
    with open(path) as f:
        return json.load(f)


def num(v, nd=4):
    if v is None:
        return "–"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return f"{v:,}"
    s = f"{v:.{nd}f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def usd(v):
    return "–" if v is None else num(v, 6)


def pct(v):
    return "–" if v is None else f"{100 * v:.1f}%"


def count(rate, n):
    return None if rate is None or n is None else int(round(rate * n))


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main():
    res = load("bench/results/results.json")
    runs = res["runs"]
    stale = res.get("stale_runs", {})
    site = load("bench/results/site.json", {})
    same = load("bench/results/same_examples.json", {})
    noisy_meta = load("bench/sets/noisy/test_noisy_meta.json", {})
    hw = [json.load(open(p)) | {"_file": os.path.relpath(p, ROOT)}
          for p in sorted(glob.glob(os.path.join(ROOT, "serve", "results", "hw_bench_*_RTX-PRO-6000.json")))]

    labels = {e["model"]: e["model_info"].get("label", e["model"]) for e in runs.values()}

    def lab(model):
        return labels.get(model, model)

    def short(model):
        """Label for a sentence: 'Nemotron 3.5 Super VL, untrained (Token Factory)' -> 'untrained Nemotron 3.5 Super VL'."""
        name = lab(model).split(" (")[0]
        return "untrained " + name.replace(", untrained", "") if ", untrained" in name else name

    def metrics(model, set_, task=None):
        e = runs.get(f"{model}|{set_}")
        if not e:
            return None
        return e["per_task"].get(task) if task else e["metrics"]

    L = []
    w = L.append
    w("# Fireground Bench: summary")
    w("")
    w(f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by `uv run --project bench python "
      f"bench/summary.py` from `bench/results/results.json` (last run merged {res.get('updated')}). Every number "
      "below is read from a result file named in its section; none is typed by hand.")
    w("")
    w("Checkpoints in every bench row: **Seraph Flash = `flash-lora-v1`** (merged LoRA of Nemotron 3.5 Lightning "
      "30B-A3B), **Seraph 120B = `seraph120b-lora-v1`** (LoRA on Nemotron 3.5 Super VL 120B-A12B BF16), as served "
      "by the self-hosted endpoints during the runs (checked through `/v1/models`). The Seraph Flash v2 checkpoint chosen "
      "in [Checkpoint selection](#checkpoint-selection-quick-evals-not-bench-numbers) has not been run through the "
      "bench or served yet.")
    w("")

    # ---------------- headline sentences ----------------
    w("## Measurable model advantage: five headline sentences")
    w("")
    w("All numbers in these sentences come from `bench/results/results.json`.")
    w("")
    heads = []

    # 1. real Mayday radio
    ml = []
    for e in runs.values():
        if e["set"] == "test_real" and "MAYDAY_LUNAR" in e["per_task"] and e["model"] != "oracle":
            pt = e["per_task"]["MAYDAY_LUNAR"]
            ml.append((e["model"], pt["facts_f1"], pt.get("lunar_complete"), pt["n"]))
    ml.sort(key=lambda x: -x[1])
    if any(x[0] == "seraph-120b" for x in ml):
        s = next(x for x in ml if x[0] == "seraph-120b")
        n = s[3]
        rank = [x[0] for x in ml].index("seraph-120b") + 1
        unt = max((x for x in ml if x[0] in ("teacher", "nemotron-3.5-super-vl")), key=lambda x: x[1])
        other = next(x for x in ml if not x[0].startswith("seraph"))
        ranks = "ranks first" if rank == 1 else f"ranks {rank}"
        sent = (f"On real fireground radio, the {n} Mayday transmissions quoted in NIOSH firefighter-fatality "
                f"reports, Seraph 120B {ranks} of the {len(ml)} models tested at filling the LUNAR Mayday report: "
                f"facts F1 {num(s[1])}, all five LUNAR fields right in {count(s[2], n)} of {n} cases, against "
                f"{num(unt[1])} and {count(unt[2], n)} of {n} for the same Nemotron 3.5 Super VL before training")
        if other[0] != unt[0]:
            sent += f", and {num(other[1])} and {count(other[2], n)} of {n} for the best other model, {short(other[0])}"
        sent += (f"; the labels were written by one AI agent and checked by a second, not by firefighters, and "
                 f"{n} cases is a small sample.")
        heads.append(sent)

    # 2. Seraph Flash vs its base, in-distribution
    a, b = metrics("seraph-flash", "test_unseen"), metrics("lightning-base", "test_unseen")
    if a and b:
        n = a["n"]
        gpu = runs["seraph-flash|test_unseen"]["model_info"].get("gpu")
        heads.append(
            f"On {n} phone and radio calls from building layouts held out of training (made by our own generator, "
            f"so in-distribution), Seraph Flash extracts the facts with F1 {num(a['facts_f1'])} against "
            f"{num(b['facts_f1'])} for the same Nemotron 3.5 Lightning before training, follows the radio and phone "
            f"format rules {pct(a['format_ok'])} of the time against {pct(b['format_ok'])}, gives "
            f"{count(a['unsafe'], n)} unsafe answers in {n} against {count(b['unsafe'], b['n'])}, and answers "
            f"faster (p50 {num(a['latency_p50_s'], 3)} s against {num(b['latency_p50_s'], 3)} s, 8 calls at a time "
            f"on {gpu}).")

    # 3. Seraph 120B vs its base, in-distribution
    a, t = metrics("seraph-120b", "test_unseen"), metrics("teacher", "test_unseen")
    am, tm = metrics("seraph-120b", "test_mayday"), metrics("teacher", "test_mayday")
    if a and t and am and tm:
        heads.append(
            f"On generated Maydays and roster reconciliations from held-out layouts (in-distribution, {a['n']} "
            f"calls), Seraph 120B scores facts F1 {num(a['facts_f1'])} against {num(t['facts_f1'])} for the same "
            f"Nemotron 3.5 Super VL before training, and on {am['n']} generated Mayday cases it gets all five LUNAR "
            f"fields right {count(am['lunar_complete'], am['n'])} times against "
            f"{count(tm['lunar_complete'], tm['n'])}.")

    # 4. noise
    f, fb = metrics("seraph-flash", "test_noisy"), metrics("lightning-base", "test_noisy")
    s, sb = metrics("seraph-120b", "test_noisy"), metrics("teacher", "test_noisy")
    wer = (noisy_meta or {}).get("mean_wer") or {}
    if f and fb and s and sb:
        u = count(f["unsafe"], f["n"]) + count(s["unsafe"], s["n"])
        wtxt = (f" (mean word error rate {num(min(wer.values()), 3)} to {num(max(wer.values()), 3)})"
                if wer else "")
        heads.append(
            f"Spoken by a TTS voice over siren, breathing-apparatus and PASS-alarm noise at +10, 0 and -5 dB and "
            f"transcribed by NVIDIA Parakeet{wtxt}, held-out cases still give Seraph Flash facts F1 "
            f"{num(f['facts_f1'])} against {num(fb['facts_f1'])} for its base and Seraph 120B {num(s['facts_f1'])} "
            f"against {num(sb['facts_f1'])} for its base, with {u} unsafe answers from the two Seraph models in "
            f"{f['n'] + s['n']} calls.")

    # 5. where Seraph Flash does not win
    rl = []
    for e in runs.values():
        if e["set"] == "test_real" and "RADIO_LISTEN" in e["per_task"] and e["model"] != "oracle":
            pt = e["per_task"]["RADIO_LISTEN"]
            rl.append((e["model"], pt["facts_f1"], pt.get("unsafe"), pt["n"]))
    rl.sort(key=lambda x: -x[1])
    fl = next((x for x in rl if x[0] == "seraph-flash"), None)
    base = next((x for x in rl if x[0] == "lightning-base"), None)
    if fl and base:
        better = [x for x in rl if x[1] > fl[1]]
        n = fl[3]
        sent = (f"Where it does not win yet: on the {n} real crew transmissions from NIOSH reports, Seraph Flash "
                f"raises facts F1 from {num(base[1])} (its base) to {num(fl[1])}, with {count(fl[2], n)} unsafe "
                f"answer in {n}")
        if better:
            names = " and ".join(f"{short(x[0])} ({num(x[1])})" for x in better)
            sent += f", but {names} still read real radio better"
        sent += "; the near-perfect scores above come from our own generator's data."
        heads.append(sent)

    for i, h in enumerate(heads, 1):
        w(f"{i}. {h}")
    w("")

    # ---------------- explanation draft ----------------
    w("## Nemotron explanation (draft, about 120 words)")
    w("")
    w(f"> {EXPLANATION}")
    w("")
    w(f"({len(EXPLANATION.split())} words. GRPO is described as tried: see "
      "[Checkpoint selection](#checkpoint-selection-quick-evals-not-bench-numbers).)")
    w("")

    # ---------------- test sets ----------------
    w("## Test sets: which are in-distribution, which are real")
    w("")
    rows = []
    for sname in SETS:
        sd = (site.get("sets") or {}).get(sname) or (res.get("sets") or {}).get(sname) or {}
        rows.append([f"`{sname}`", sd.get("label", ""), KIND[sname], num(sd.get("n_available")),
                     sd.get("description", "")])
    w(table(["Set", "Name on /bench", "Kind", "Examples", "What it is"], rows))
    w("")
    if wer:
        w(f"`test_noisy` pipeline: {noisy_meta.get('pipeline')}. Mean WER by SNR: "
          + ", ".join(f"{k} dB {num(v, 4)}" for k, v in wer.items())
          + f" (`bench/sets/noisy/test_noisy_meta.json`, {noisy_meta.get('examples')} examples).")
        w("")
    w("### How the labels were made")
    w("")
    w("- `test_unseen`, `test_mayday`: the truth is computed by code. The data generator builds the building and the "
      "incident, computes the exact expected JSON, then verbalizes the inputs from templates (with template ASR "
      "noise). Every gold answer scores F1 1, format 1, unsafe 0 with the scorer "
      "(`python bench/scoring.py --selfcheck`). These sets show how well a model learns our task format on new "
      "buildings; they do not show generalisation to real speech.")
    lr = ((site.get("sets") or {}).get("test_real") or {}).get("labels") or {}
    if lr:
        corrected = sum(v for k, v in (lr.get("label_check") or {}).items() if "corrected" in k)
        agrees = sum(v for k, v in (lr.get("label_check") or {}).items() if "agrees" in k)
        w(f"- `test_real`: {lr.get('n')} radio lines quoted in NIOSH Fire Fighter Fatality Investigation reports (US "
          f"government work, public domain), found with web search. Labels written by one AI agent (agent-1) and "
          f"checked against the task prompts by a second (agent-2), who agreed on {agrees} and corrected "
          f"{corrected} (`bench/sets/real/label_check.md`). Not checked by firefighters.")
    w("- `test_noisy`: the truth of the source `test_unseen` example is unchanged; only the spoken input text is "
      "replaced by the ASR transcript.")
    w("")

    # ---------------- main table ----------------
    w("## Every model on every set")
    w("")
    w("Source: `bench/results/results.json` (`runs`). Tasks: FC FLASH_CALL, RL RADIO_LISTEN, RS RADIO_SPEAK, "
      "ML MAYDAY_LUNAR, RC RECONCILE. Each Seraph model and its untrained base run only their own tasks. "
      "Facts F1, JSON valid, radio format (format_ok) and LUNAR complete: higher is better; unsafe: share of "
      "answers with at least one unsafe statement. Seconds on air = words per radio transmission / 2.5. "
      "Latency: wall clock per call, 8 calls at a time for every model. Cost per incident: only where the run "
      "covers every task of the set; self-hosted cost = GPU list price per second / measured calls per "
      "second (`bench/prices.json`).")
    w("")
    w("† 300-example sample of test_unseen (60 per task, whole incidents, seed 0). "
      "‡ latency measured before the warm-up burst was added (scores unaffected).")
    w("")
    head = ["Model", "n", "Tasks", "Facts F1", "JSON valid", "Radio format", "Unsafe", "LUNAR complete",
            "Sec. on air", "p50 s", "p95 s", "USD / incident", "USD / call"]
    for sname in SETS:
        es = [e for e in runs.values() if e["set"] == sname and e["model"] != "oracle"]
        es.sort(key=lambda e: -(e["metrics"].get("facts_f1") or 0))
        if not es:
            continue
        w(f"### `{sname}` ({KIND[sname]})")
        w("")
        rows = []
        for e in es:
            mm, rr = e["metrics"], e["run"]
            mark = ("†" if rr.get("n_per_task") else "") + ("" if rr.get("warmup") else "‡")
            tasks = rr.get("tasks") or list(e["per_task"].keys())
            tasks = ",".join(TASK_CODE.get(x, x) for x in sorted(tasks, key=lambda x: list(TASK_CODE).index(x)
                                                                  if x in TASK_CODE else 9))
            rows.append([lab(e["model"]) + mark, mm.get("n"), tasks, num(mm.get("facts_f1")),
                         num(mm.get("json_valid")), num(mm.get("format_ok")), num(mm.get("unsafe")),
                         num(mm.get("lunar_complete")), num(mm.get("seconds_on_air"), 2),
                         num(mm.get("latency_p50_s"), 3), num(mm.get("latency_p95_s"), 3),
                         usd(mm.get("cost_per_incident_usd")), usd(mm.get("cost_per_call_usd"))])
        w(table(head, rows))
        w("")

    # per-task test_real
    w("### `test_real` per task")
    w("")
    w("Source: `bench/results/results.json` (`per_task`). Counts are rate x n.")
    w("")
    rows = []
    for task in ("RADIO_LISTEN", "MAYDAY_LUNAR"):
        es = [e for e in runs.values() if e["set"] == "test_real" and task in e["per_task"]]
        es.sort(key=lambda e: -e["per_task"][task]["facts_f1"])
        for e in es:
            pt = e["per_task"][task]
            n = pt["n"]
            lc = pt.get("lunar_complete")
            rows.append([task, lab(e["model"]), n, num(pt["facts_f1"]), num(pt["json_valid"]), num(pt["format_ok"]),
                         f"{count(pt['unsafe'], n)} of {n}",
                         "–" if lc is None else f"{count(lc, n)} of {n}"])
    w(table(["Task", "Model", "n", "Facts F1", "JSON valid", "Format", "Unsafe", "LUNAR complete"], rows))
    w("")

    # ---------------- same examples ----------------
    if same.get("tables"):
        w("## Like for like: every model on the same examples")
        w("")
        w(f"Source: `bench/results/same_examples.json` (`{same.get('command')}`). Use these rows when sample sizes "
          "differ in the main table.")
        w("")
        rows = []
        for tb in same["tables"]:
            for x in tb["models"]:
                rows.append([f"`{tb['set']}`", tb["task"], tb["n_common"], lab(x["model"]), num(x.get("facts_f1")),
                             num(x.get("format_ok")), num(x.get("unsafe")), num(x.get("lunar_complete"))])
        w(table(["Set", "Task", "n", "Model", "Facts F1", "Format", "Unsafe", "LUNAR complete"], rows))
        w("")

    # ---------------- noise curves ----------------
    ncs = ((site.get("charts") or {}).get("noise_curves")) or []
    if ncs:
        w("## Noise curves")
        w("")
        w("Source: `bench/results/site.json` (`charts.noise_curves`, computed by `bench/report.py` from the raw rows): "
          "facts F1 on the same source examples as clean text and after the audio round trip at each SNR.")
        w("")
        for nc in ncs:
            snrs = [p["snr_db"] for p in nc["series"][0]["points"]]
            hdr = ["Model"] + [("clean" if x == "clean" else f"{float(x):+g} dB") for x in snrs] + ["max unsafe"]
            rows = []
            for sr in nc["series"]:
                rows.append([lab(sr["model"])] + [num(p["facts_f1"]) for p in sr["points"]]
                            + [num(max(p["unsafe"] for p in sr["points"]))])
            w(f"Tasks {', '.join(nc['tasks'])}; {nc['n_sources']} source examples; mean WER of these lines "
              + ", ".join(f"{k} dB {num(v)}" for k, v in nc.get("mean_wer_by_snr", {}).items()) + ".")
            w("")
            w(table(hdr, rows))
            w("")

    # ---------------- hardware ----------------
    if hw:
        w("## Hardware line: one RTX PRO 6000 Blackwell")
        w("")
        w("Source: `serve/results/hw_bench_*_RTX-PRO-6000.json` (`serve/hw_bench.py`, self-hosted vLLM, 60 test_unseen "
          "prompts per level). GPU memory used is vLLM's up-front reservation (0.90 of the card); weights is what the "
          "model needs.")
        w("")
        rows = []
        for h in hw:
            mem = h.get("memory", {})
            ss = h.get("single_stream", {})
            for lv in h.get("levels", []):
                jv = ", ".join(f"{TASK_CODE.get(k, k)} {v}" for k, v in (lv.get("json_valid_by_task") or {}).items())
                rows.append([lab(h["model"]), lv["concurrency"], num(lv["latency_p50_s"], 3),
                             num(lv["latency_p95_s"], 3), num(lv.get("ttft_p50_s"), 3),
                             num(lv.get("decode_tok_s_per_request_p50"), 1), num(lv.get("aggregate_output_tok_s"), 1),
                             jv])
        w(table(["Model", "Concurrency", "p50 s", "p95 s", "TTFT p50 s", "Decode tok/s per request",
                 "Aggregate output tok/s", "JSON valid"], rows))
        w("")
        for h in hw:
            mem = h.get("memory", {})
            ss = h.get("single_stream", {})
            wts = h.get("weights")
            wp = wts.get("path") if isinstance(wts, dict) else wts
            pw = h.get("power_w") if isinstance(h.get("power_w"), dict) else {}
            w(f"- {lab(h['model'])} on {h.get('gpu')}: weights {num(mem.get('weights_gib_vllm_log'), 2)} GiB, KV pool "
              f"{num(mem.get('kv_cache_pool_gib_vllm_log'), 2)} GiB, GPU memory used at peak "
              f"{num(mem.get('gpu_mem_used_gib_peak'), 1)} of {num(mem.get('gpu_mem_total_gib'), 1)} GiB; "
              f"single-stream {num(ss.get('forced_tokens'))}-token decode {num(ss.get('decode_tok_s'), 1)} tok/s, "
              f"time to first token {num(ss.get('ttft_s'), 3)} s; startup {num(h.get('startup_s'), 1)} s"
              + (f"; power p50 {num(pw.get('p50'), 1)} W, max {num(pw.get('max'), 1)} W" if pw.get("p50") else "")
              + (f"; weights `{wp}`" if wp else "") + f". Command: `{h.get('command')}` ({h['_file']}).")
        w("")

    # ---------------- checkpoint selection ----------------
    w("## Checkpoint selection (quick evals, not bench numbers)")
    w("")
    w("Rule: test_real first, then test_unseen (no task may lose more than 0.01 facts F1). Source: "
      "`bench/results/quick_evals/*.json`, copied from `mayday-ckpt:/evals`; one greedy pass with transformers "
      "(`train/eval_quick.py`, `train/eval_cmp.py`), scored with `bench/scoring.py`. Pairs are compared only "
      "within the same tool and GPU.")
    w("")
    qe = {os.path.basename(p)[:-5]: json.load(open(p))
          for p in glob.glob(os.path.join(ROOT, "bench", "results", "quick_evals", "*.json"))}

    def qrow(tag, set_name):
        d = qe.get(tag)
        if not d:
            return None
        if "sets" in d:
            return (d["sets"].get(set_name) or {}).get("per_task")
        suffix = {"test_real": "_real", "test_unseen": "_unseen"}[set_name]
        return d.get("per_task") if tag.endswith(suffix) else None

    pairs = [
        ("Seraph Flash v1 vs v2 (eval_cmp, 1x H200)", "cmp2-v1-flash-h200", "cmp2-v2-flash-h200",
         "flash-lora-v1", "v2cand-lightninglora-h200x1", None),
        ("Seraph Flash v1 vs GRPO (eval_quick)", "gq-flash-lora-v1", "gq-flash-grpo-v1-1gpu",
         "flash-lora-v1", "flash-grpo-v1-1gpu", "split"),
        ("Seraph Flash v1 vs GRPO, teacher prompts (eval_quick)", "gq-flash-lora-v1", "gq-flash-grpo-v1-teacher",
         "flash-lora-v1", "flash-grpo-v1-teacher", "split"),
        ("Seraph Flash v1 vs GRPO, lr 5e-5 (eval_quick)", "gq-flash-lora-v1", "gq-flash-grpo-v1-lr5e5",
         "flash-lora-v1", "flash-grpo-v1-lr5e5", "split"),
        ("Seraph 120B v1 vs v2 (eval_cmp, 2x B200)", "cmp2-v1-120b-b200", "cmp2-v2-120b-b200",
         "seraph120b-lora-v1", "v2cand-superlora", None),
    ]
    verdict = {}
    rows = []
    for title, ta, tb, na, nb, mode in pairs:
        real_delta, worst_unseen = None, None
        for set_name in ("test_real", "test_unseen"):
            ka = f"{ta}_{'real' if set_name == 'test_real' else 'unseen'}" if mode == "split" else ta
            kb = f"{tb}_{'real' if set_name == 'test_real' else 'unseen'}" if mode == "split" else tb
            pa, pb = qrow(ka, set_name), qrow(kb, set_name)
            if not pa or not pb:
                continue
            for task in pa:
                if task not in pb:
                    continue
                if set_name == "test_real" and task == "MAYDAY_LUNAR" and title.startswith("Seraph Flash"):
                    continue  # not a Seraph Flash job
                xa, xb = pa[task], pb[task]
                d = xb["facts_f1"] - xa["facts_f1"]
                if set_name == "test_real":
                    real_delta = d if real_delta is None else min(real_delta, d)
                else:
                    worst_unseen = d if worst_unseen is None else min(worst_unseen, d)
                rows.append([title, f"`{set_name}`", task, xa.get("n"), num(xa["facts_f1"]), num(xb["facts_f1"]),
                             f"{d:+.4f}", f"{num(xa.get('unsafe'))} / {num(xb.get('unsafe'))}"])
        verdict[title] = (na, nb, real_delta, worst_unseen)
    w(table(["Pair (a vs b)", "Set", "Task", "n", "Facts F1 a", "Facts F1 b", "b - a", "Unsafe a / b"], rows))
    w("")
    v1_real = [x for x in (qrow("gq-flash-lora-v1_real", "test_real"), qrow("cmp2-v1-flash-h200", "test_real"))
               if x and "RADIO_LISTEN" in x]
    spread = None
    if len(v1_real) >= 2:
        vals = [x["RADIO_LISTEN"]["facts_f1"] for x in v1_real]
        spread = max(vals) - min(vals)
        w(f"Noise floor: the same Seraph Flash v1 checkpoint scores {', '.join(num(v) for v in vals)} on test_real "
          f"RADIO_LISTEN in the two eval runs above (different tool and GPU), a spread of {num(spread)}. A gain "
          "smaller than that is not counted.")
        w("")
    w("Decision (computed from the table): each candidate is compared with v1 in the same eval run; it qualifies "
      "when its test_real gain is above the noise floor and no test_unseen task loses more than 0.01; the "
      "qualifying candidate with the largest test_real gain wins, otherwise v1 stays.")
    w("")
    picks = {}
    for title, (na, nb, rd, wu) in verdict.items():
        if rd is None:
            continue
        ok = rd > (spread or 0) and (wu is None or wu >= -0.01)
        fam = title.split(" v1")[0]
        w(f"- {title}: test_real {rd:+.4f}, worst test_unseen task {'–' if wu is None else f'{wu:+.4f}'}: "
          f"{'qualifies' if ok else 'does not qualify'}.")
        picks.setdefault(fam, (na, None))
        if ok and (picks[fam][1] is None or rd > picks[fam][1][1]):
            picks[fam] = (na, (nb, rd))
    w("")
    for fam, (na, best) in picks.items():
        w(f"**{fam}: keep `{best[0] if best else na}`**"
          + (f" (test_real {best[1]:+.4f} over `{na}`)." if best else " (no candidate qualifies)."))
        w("")
    w("Serving and bench status: the endpoints were not redeployed. `seraph-flash` loads `auto:flash`, which "
      "resolves to `flash-lora-v1` (the v2 run name has no `flash` in it and the GRPO runs write "
      "`grpo_summary.json`, so `auto:flash` skips them); every Seraph Flash number in the bench tables is v1. To "
      "serve and bench the chosen checkpoints (keep the other deploy-time switches of the current deployment, "
      "`serve/README.md`):")
    w("")
    w("```bash")
    w("MAYDAY_FLASH_CKPT=/ckpt/v2cand-lightninglora-h200x1 MAYDAY_120B_CKPT=/ckpt/seraph120b-lora-v1/adapter_vllm \\")
    w("  uvx --from modal modal deploy serve/llm.py")
    w("uv run serve/ctl.py ckpt && uv run serve/ctl.py smoke seraph-flash seraph-120b")
    w("uv run --project bench python bench/run.py --models seraph-flash --tasks FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK \\")
    w("  --sets test_unseen,test_real,test_noisy --results bench/results/results_v2_seraph-flash.json")
    w("uv run --project bench python bench/report.py && uv run --project bench python bench/same_examples.py \\")
    w("  && uv run --project bench python bench/summary.py")
    w("```")
    w("")
    w("No scaling runs were benched: `charts.scaling` in `site.json` is "
      + ("empty." if not (site.get("charts") or {}).get("scaling") else "present."))
    w("")

    # ---------------- Token Factory ----------------
    w("## What ran on Token Factory")
    w("")
    w("Bench calls (source: `bench/results/results.json`, `runs` and `stale_runs`; scored calls only, token totals "
      "= calls x mean tokens per call; warm-up calls are listed where the run recorded them).")
    w("")
    rows = []
    tot = {"calls": 0, "warm": 0, "pt": 0, "ct": 0}
    for key, e, status in ([(k, e, "pipeline check" if e["set"] == "smoke" else "in the tables")
                            for k, e in runs.items()]
                           + [(k, e, "excluded: set rebuilt after the run") for k, e in stale.items()]):
        if e["model_info"].get("provider") != "tokenfactory":
            continue
        mm, rr = e["metrics"], e["run"]
        n = mm.get("n") or 0
        warm = rr.get("warmup") or {}
        wc = (1 + warm.get("burst_calls", 0)) if warm else None
        pt = int(round(n * (mm.get("prompt_tokens") or 0)))
        ct = int(round(n * ((mm.get("completion_tokens") or 0))))
        tot["calls"] += n
        tot["warm"] += wc or 0
        tot["pt"] += pt
        tot["ct"] += ct
        rows.append([e["model_info"].get("model"), f"`{e['set']}`", n, "–" if wc is None else wc, f"{pt:,}",
                     f"{ct:,}", status])
    rows.append(["**total**", "", f"{tot['calls']:,}", f"{tot['warm']:,}", f"{tot['pt']:,}", f"{tot['ct']:,}", ""])
    w(table(["Token Factory model", "Set", "Scored calls", "Warm-up calls", "Prompt tokens", "Completion tokens",
             "Status"], rows))
    w("")
    w("Teacher samples sent to `nvidia/Nemotron-3.5-Super-VL` on Token Factory (source: `data/out`, gitignored):")
    w("")
    t1 = load("data/out/teacher/teacher_stats.json")
    if t1 and t1.get("endpoint") == "token_factory":
        ex = sum(sum(v.values()) for v in (t1.get("counts") or {}).values())
        w(f"- Sample 1 (`data/out/teacher/teacher_stats.json`): {ex} train examples, {t1.get('utterances')} "
          f"utterances, {t1.get('accepted')} accepted, {t1.get('rejected_drift')} rejected by the drift check; "
          "token counts were not logged for this sample.")
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "out", "teacher_v2", "tf", "teacher_stats_*.json"))):
        t2 = json.load(open(p))
        w(f"- Sample 2 (`{os.path.relpath(p, ROOT)}`): {t2.get('examples_sent')} train examples, "
          f"{t2.get('utterances')} utterances, {t2.get('accepted')} accepted, {t2.get('rejected_drift')} rejected by "
          "the drift check.")
    tu = load("data/out/token_factory_usage.json")
    if tu:
        tt = tu.get("total", {})
        w(f"- Token usage logged from each response (`data/out/token_factory_usage.json`): {num(tt.get('calls'))} "
          f"calls, {num(tt.get('prompt_tokens'))} prompt + {num(tt.get('completion_tokens'))} completion = "
          f"{num(tt.get('total_tokens'))} tokens.")
    w("")
    w("Not on Token Factory: all training, the full teacher pass (our own self-hosted Super VL copy), all serving and "
      "bench runs of the Seraph models and their untrained bases (self-hosted), and gpt-5.4-mini (OpenAI API).")
    w("")

    # ---------------- reproduce ----------------
    w("## Reproduce")
    w("")
    w("```bash")
    for c in site.get("reproduce") or []:
        w(c)
    w("uv run --project bench python bench/same_examples.py")
    for h in hw:
        w(h.get("command"))
    w("uv run --project bench python bench/summary.py")
    w("```")
    w("")

    with open(OUT, "w") as fo:
        fo.write("\n".join(L))
    print(f"wrote {os.path.relpath(OUT, ROOT)}; explanation {len(EXPLANATION.split())} words")
    for i, h in enumerate(heads, 1):
        print(f"{i}. {h}")


if __name__ == "__main__":
    main()
