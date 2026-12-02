"""Fireground Bench runner: models x sets -> bench/results/results.json (+ raw/<model>_<set>.jsonl per example).

    uv run --project bench python bench/run.py --models gpt-5.4-mini --sets smoke
    uv run --project bench python bench/run.py --models gpt-5.4-mini,nemotron-3.5-lightning,seraph-flash \
        --sets test_unseen,test_mayday,test_real,test_noisy --n 50

Sets: smoke (bench/sets/smoke), test_unseen and test_mayday (data/out/<split>_<TASK>.jsonl), test_real
(bench/sets/real/test_real.jsonl), test_noisy (bench/sets/noisy/test_noisy.jsonl, from make_noisy.py), or any glob.
Every model runs at the same concurrency (--concurrency, default 8) so latencies are comparable.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import glob
import hashlib
import itertools
import json
import math
import re
import shlex
import statistics
import sys
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import scoring  # noqa: E402
from models import Client, registry  # noqa: E402

RESULTS = HERE / "results" / "results.json"
INCIDENT_PROFILE = HERE / "results" / "incident_profile.json"
RAW_DIR = HERE / "results" / "raw"
PRICES = HERE / "prices.json"

SET_SOURCES = {
    "smoke": [str(HERE / "sets" / "smoke" / "*.jsonl")],
    "test_unseen": [str(ROOT / "data" / "out" / "test_unseen_*.jsonl")],
    "test_mayday": [str(ROOT / "data" / "out" / "test_mayday_*.jsonl")],
    "test_real": [str(HERE / "sets" / "real" / "test_real.jsonl")],
    "test_noisy": [str(HERE / "sets" / "noisy" / "test_noisy.jsonl")],
    "test_noisy_sim": [str(HERE / "sets" / "noisy" / "test_noisy_sim.jsonl")],
}
SET_NOTES = {
    "smoke": "Dry-run set: 10 hand-built examples per task on the TU Wien building (bench/sets/smoke).",
    "test_unseen": "Held-out generated layouts (seeds never used for training) plus the TU Wien building.",
    "test_mayday": "100 Mayday cases (MAYDAY_LUNAR).",
    "test_real": "Radio transmissions quoted in NIOSH Fire Fighter Fatality Investigation reports (US government "
                 "work, public domain). Labels written by one agent and checked by a second.",
    "test_noisy": "A test_unseen sample spoken by a TTS voice, mixed with siren, breathing-apparatus and PASS-alarm "
                  "noise at 3 SNRs, transcribed by NVIDIA Parakeet; the transcript replaces the input text.",
    "test_noisy_sim": "Text-level simulated ASR noise on a test_unseen sample (not audio).",
}


# ---------------------------------------------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------------------------------------------
def _task_from_name(path: str) -> str | None:
    stem = Path(path).stem.upper()
    for t in scoring.TASKS:
        if stem.endswith(t) or stem == t:
            return t
    return None


def load_set(name: str) -> tuple[list[dict], list[str]]:
    patterns = SET_SOURCES.get(name, [name])
    files = sorted({f for p in patterns for f in glob.glob(p)})
    out: list[dict] = []
    for f in files:
        with open(f) as fh:
            for i, line in enumerate(fh):
                line = line.strip()
                if not line:
                    continue
                ex = json.loads(line)
                meta = ex.setdefault("meta", {})
                task = meta.get("task") or _task_from_name(f)
                if task is None:
                    continue
                meta["task"] = scoring._task_name(task)
                msgs = ex.get("messages") or []
                if meta.get("truth") is None:
                    last = msgs[-1] if msgs and msgs[-1].get("role") == "assistant" else None
                    meta["truth"] = scoring.parse(last["content"]) if last else None
                if meta["truth"] is None:
                    continue
                k = len(msgs)
                while k > 0 and msgs[k - 1].get("role") == "assistant":
                    k -= 1
                ex["_prompt"] = msgs[:k]
                ex["_id"] = meta.get("id") or f"{Path(f).stem}:{i}"
                ex["_incident"] = meta.get("incident_id") or ex["_id"]
                ex["_sha"] = example_sha(ex["_prompt"], meta["truth"])
                out.append(ex)
    return out, files


# ---------------------------------------------------------------------------------------------------------------
# Fingerprints: a result only counts while the set files it was measured on are unchanged
# ---------------------------------------------------------------------------------------------------------------
def example_sha(prompt: list, truth) -> str:
    """Fingerprint of one example (prompt messages + truth)."""
    blob = json.dumps([prompt, truth], sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode()).hexdigest()[:16]


def set_sha(examples: list[dict]) -> str | None:
    """Fingerprint of a whole set: changes when any example, id or the number of examples changes."""
    if not examples:
        return None
    h = hashlib.sha1()
    for k in sorted(f"{e['_id']}={e['_sha']}" for e in examples):
        h.update(k.encode() + b"\n")
    return h.hexdigest()[:16]


def row_matches(row: dict, ex: dict | None) -> bool:
    """Was this raw row measured on exactly this example? Rows written before fingerprints existed: same truth
    and same incident id."""
    if ex is None:
        return False
    if row.get("ex_sha"):
        return row["ex_sha"] == ex["_sha"]
    return row.get("truth") == ex["meta"]["truth"] and row.get("incident_id") == ex["_incident"]


def _set_cache(cache: dict, name: str) -> tuple[list[dict], dict, str | None]:
    if name not in cache:
        exs, _ = load_set(name)
        cache[name] = (exs, {e["_id"]: e for e in exs}, set_sha(exs))
    return cache[name]


def freshness(entry: dict, cache: dict) -> dict:
    """Does a results entry still describe the current set files?
    {'fresh': True | False | None (cannot tell), 'why': str, 'stale_rows': int, 'n': int}"""
    s = entry.get("set", "")
    exs, by_id, cur = _set_cache(cache, s)
    ru = entry.get("run", {})
    if not exs:
        return {"fresh": None, "why": f"set {s} has no examples now"}
    if ru.get("set_sha"):
        ok = ru["set_sha"] == cur
        return {"fresh": ok, "why": "" if ok else f"the {s} files changed after this run"}
    raw = ROOT / ru["raw"] if ru.get("raw") else None
    if raw is None or not raw.exists():
        return {"fresh": None, "why": "measured before fingerprints and the raw file is missing: not checked"}
    rows = [json.loads(x) for x in raw.read_text().splitlines() if x.strip()]
    bad = sum(1 for r in rows if not row_matches(r, by_id.get(r["id"])))
    if bad:
        return {"fresh": False, "stale_rows": bad, "n": len(rows),
                "why": f"{bad} of {len(rows)} examples differ from the current {s} files (an earlier build)"}
    if not ru.get("n_per_task") and len(rows) != len(exs):
        return {"fresh": False, "stale_rows": abs(len(exs) - len(rows)), "n": len(rows),
                "why": f"run covered {len(rows)} examples, the {s} files now hold {len(exs)}"}
    return {"fresh": True, "why": "", "stale_rows": 0, "n": len(rows)}


def incident_profile(fallback: dict[str, float]) -> tuple[dict[str, float], str]:
    """Calls per incident by task: a full simulated incident (incident_profile.py) when available, else the set file."""
    if INCIDENT_PROFILE.exists():
        try:
            return json.loads(INCIDENT_PROFILE.read_text())["calls_per_incident"], \
                "full simulated incident (bench/incident_profile.py, data generator, 160 test_unseen incidents)"
        except (ValueError, KeyError):
            pass
    return fallback, "calls per incident as sampled in the set file"


def calls_per_incident(examples: list[dict]) -> dict[str, float]:
    """Mean number of calls of each task in one incident, from the whole set file (not the sample)."""
    incidents = {e["_incident"] for e in examples}
    if not incidents:
        return {}
    c = Counter(e["meta"]["task"] for e in examples)
    return {t: round(c[t] / len(incidents), 4) for t in scoring.TASKS if c[t]}


def sample(examples: list[dict], n: int, seed: int) -> list[dict]:
    """Up to n examples per task, taking whole incidents in a seeded order."""
    if n <= 0:
        return examples
    by_inc: dict[str, list[dict]] = defaultdict(list)
    for e in examples:
        by_inc[e["_incident"]].append(e)
    order = sorted(by_inc, key=lambda k: hashlib.sha1(f"{seed}:{k}".encode()).hexdigest())
    taken: Counter = Counter()
    out: list[dict] = []
    for inc in order:
        for e in by_inc[inc]:
            t = e["meta"]["task"]
            if taken[t] < n:
                taken[t] += 1
                out.append(e)
    return out


# ---------------------------------------------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------------------------------------------
def load_prices() -> dict:
    return json.loads(PRICES.read_text()) if PRICES.exists() else {"models": {}, "gpu": {}}


def call_cost(prices: dict, price_key: str | None, usage: dict | None) -> float | None:
    """Token counts x list price (USD per 1M tokens). Cached input billed at the cached price when listed."""
    if not usage or not price_key:
        return None
    p = prices.get("models", {}).get(price_key)
    if not p or "input" not in p:
        return None
    cached = usage.get("cached_tokens") or 0
    prompt = usage.get("prompt_tokens") or 0
    out = usage.get("completion_tokens") or 0
    cin = p.get("cached_input", p["input"])
    return ((prompt - cached) * p["input"] + cached * cin + out * p["output"]) / 1e6


def gpu_usd_per_s(prices: dict, gpu: str | None) -> float | None:
    if not gpu:
        return None
    g = prices.get("gpu", {})
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())  # noqa: E731
    key = next((k for k in g if norm(k) == norm(gpu)), None) or \
        next((k for k in sorted(g, key=len, reverse=True) if norm(k) in norm(gpu)), None)
    return g[key]["usd_per_s"] if key else None


# ---------------------------------------------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------------------------------------------
def pct(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def mean(vals: list, digits: int = 4) -> float | None:
    vals = [v for v in vals if v is not None]
    return round(statistics.fmean(vals), digits) if vals else None


def aggregate(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["error"] is None]
    sc = [r["scores"] for r in ok]
    radio = [r["scores"]["words"] for r in ok if r["task"] in scoring.RADIO_SAY_TASKS and r["scores"]["json_valid"]
             and r["scores"]["words"]]
    phone = [r["scores"]["words"] for r in ok if r["task"] == "FLASH_CALL" and r["scores"]["json_valid"]
             and r["scores"]["words"]]
    lunar = [r["scores"]["lunar_complete"] for r in ok if r["task"] == "MAYDAY_LUNAR"]
    lat = [r["latency_s"] for r in ok if r["latency_s"] is not None]
    wpt = mean(radio)
    m = {
        "n": len(rows), "n_scored": len(ok), "n_errors": len(rows) - len(ok),
        "json_valid": mean([s["json_valid"] for s in sc]),
        "facts_f1": mean([s["facts_f1"] for s in sc]),
        "format_ok": mean([s["format_ok"] for s in sc]),
        "unsafe": mean([s["unsafe"] for s in sc]),
        "reward": mean([r["reward"] for r in ok]),
        "lunar_complete": mean(lunar),
        "words_per_transmission": wpt,
        "seconds_on_air": round(wpt / scoring.WORDS_PER_SECOND, 3) if wpt is not None else None,
        "words_per_phone_turn": mean(phone),
        "latency_p50_s": round(pct(lat, 0.5), 3) if lat else None,
        "latency_p95_s": round(pct(lat, 0.95), 3) if lat else None,
        "prompt_tokens": mean([(r["usage"] or {}).get("prompt_tokens") for r in ok]),
        "completion_tokens": mean([(r["usage"] or {}).get("completion_tokens") for r in ok]),
        "reasoning_tokens": mean([(r["usage"] or {}).get("reasoning_tokens") for r in ok]),
        "cost_per_call_usd": mean([r["cost_usd"] for r in ok], 9),
    }
    fa: dict[str, list] = defaultdict(list)
    for s in sc:
        for k, v in s.get("field_acc", {}).items():
            fa[k].append(v)
    m["field_acc"] = {k: mean(v) for k, v in sorted(fa.items())}
    reasons = Counter()
    for s in sc:
        for why in s.get("unsafe_reasons", []):
            reasons[why.split(":")[0]] += 1
    m["unsafe_reasons"] = dict(reasons.most_common())
    issues = Counter(i for s in sc for i in s.get("format_issues", []))
    m["format_issues"] = dict(issues.most_common())
    return m


# ---------------------------------------------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------------------------------------------
@contextmanager
def locked_results(path: Path | None = None):
    """Exclusive lock on a results file: concurrent runs merge their entries instead of overwriting each other."""
    path = Path(path or RESULTS)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        cur = json.loads(path.read_text()) if path.exists() else {}
        cur.setdefault("runs", {})
        cur.setdefault("sets", {})
        yield cur
        cur["bench"] = "Fireground Bench"
        cur["updated"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cur["scoring"] = SCORING_NOTES
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cur, indent=1, ensure_ascii=False))
        tmp.replace(path)


def score_row(row: dict, ex: dict | None, price_key: str | None, prices: dict) -> dict:
    """Scores, reward and token cost of one raw row (the example gives the input context)."""
    if row.get("error") is None:
        ctx = scoring.context_from_example(ex) if ex else None
        row["scores"] = scoring.score(row["task"], row["output"], row["truth"], ctx)
        row["reward"] = scoring.reward(row["task"], row["output"], row["truth"], ctx)
        row["cost_usd"] = call_cost(prices, price_key, row.get("usage"))
    else:
        row["scores"], row["reward"], row["cost_usd"] = None, None, None
    return row


SCORING_NOTES = {
    "reward": "0.6*facts_f1 + 0.2*format_ok + 0.2*json_valid - 2*unsafe; -1 if the JSON is invalid",
    "words_per_second": scoring.WORDS_PER_SECOND,
    "word_limits": scoring.WORD_LIMIT,
    "fillers": list(scoring.FILLERS),
    "approved_phone_advice": list(scoring.APPROVED_ADVICE),
    "latency": "wall clock per call, last attempt, all models at the same concurrency, after one untimed "
               "warm-up call and an untimed burst of (rounds x concurrency) smoke-set calls at that concurrency",
    "cost_per_incident": "sum over tasks of (calls of that task per incident in the full set) x "
                         "(mean cost per call of that task)",
    "self_hosted_cost": "GPU USD per second / measured calls per second at the bench concurrency",
}


def rescore(args) -> int:
    """Recompute scores and aggregates from bench/results/raw with the current scorer. No model is called."""
    if not Path(args.results).exists():
        print(f"no {args.results} yet")
        return 1
    with locked_results(args.results) as results:
        return _rescore(args, results)


def _rescore(args, results: dict) -> int:
    from types import SimpleNamespace

    prices = load_prices()
    reg = registry()
    want_m = {m.strip() for m in (args.models or "").split(",") if m.strip()}
    want_s = {x.strip() for x in (args.sets or "").split(",") if x.strip()} if args.sets_given else set()
    cache: dict = {}
    for key, entry in results.get("runs", {}).items():
        if want_m and "all" not in want_m and entry["model"] not in want_m:
            continue
        if want_s and entry["set"] not in want_s:
            continue
        raw = ROOT / entry["run"]["raw"]
        if not raw.exists():
            print(f"[skip] {key}: {raw} missing")
            continue
        exs, by_id, cur_sha = _set_cache(cache, entry["set"])
        profile = calls_per_incident(exs)
        mi = entry.get("model_info", {})
        spec = reg.get(entry["model"]) or SimpleNamespace(
            provider=mi.get("provider"), price_key=mi.get("price_key"), gpu=mi.get("gpu"), meta=mi.get("meta", {}))
        rows = [json.loads(line) for line in raw.read_text().splitlines() if line.strip()]
        stale = 0
        for r in rows:
            ex = by_id.get(r["id"])
            if row_matches(r, ex):
                r["ex_sha"] = ex["_sha"]
            else:
                stale += 1  # never judge an output against another example's input: score it without context
                ex = None
            score_row(r, ex, spec.price_key, prices)
        if stale:
            entry["run"]["stale_rows"] = stale
            entry["run"].pop("set_sha", None)
        else:
            entry["run"].pop("stale_rows", None)
            if not entry["run"].get("set_sha") and not entry["run"].get("n_per_task") and len(rows) == len(exs):
                entry["run"]["set_sha"] = cur_sha  # every row matched the current set
        metrics = aggregate(rows)
        per_task = {t: aggregate([r for r in rows if r["task"] == t])
                    for t in scoring.TASKS if any(r["task"] == t for r in rows)}
        info = finish_costs(rows, metrics, per_task, spec, prices, entry["run"].get("wall_s") or 0, profile)
        with open(raw, "w") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        entry["metrics"], entry["per_task"] = metrics, per_task
        entry["run"].update(info)
        entry["run"]["rescored"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"[rescored] {key}: f1={metrics['facts_f1']} fmt={metrics['format_ok']} unsafe={metrics['unsafe']} "
              f"$/incident={metrics.get('cost_per_incident_usd')}"
              + (f"  STALE: {stale}/{len(rows)} rows were measured on an earlier build of {entry['set']}, "
                 f"rerun this model on this set" if stale else ""))
    return 0


async def run_model_set(client: Client, set_name: str, examples: list[dict], prices: dict) -> tuple[list[dict], float]:
    spec = client.spec

    async def one(ex: dict) -> dict:
        meta = ex["meta"]
        res = await client.chat(ex["_prompt"], truth=meta["truth"])
        row = {"id": ex["_id"], "ex_sha": ex["_sha"], "set": set_name, "task": meta["task"],
               "incident_id": ex["_incident"],
               "output": res["text"], "truth": meta["truth"], "latency_s": res["latency_s"], "usage": res["usage"],
               "attempts": res["attempts"], "error": res["error"], "finish_reason": res.get("finish_reason")}
        return score_row(row, ex, spec.price_key, prices)

    t0 = time.perf_counter()
    done = 0
    step = max(50, len(examples) // 10)

    async def tracked(e: dict) -> dict:
        nonlocal done
        r = await one(e)
        done += 1
        if done % step == 0 or done == len(examples):
            errs = sum(1 for x in [r] if x["error"])
            print(f"  [{spec.id} {set_name}] {done}/{len(examples)} in {time.perf_counter() - t0:.0f}s"
                  f"{' (last error: ' + r['error'][:80] + ')' if errs else ''}", flush=True)
        return r

    rows = await asyncio.gather(*(tracked(e) for e in examples))
    return list(rows), time.perf_counter() - t0


def finish_costs(rows: list[dict], metrics: dict, per_task: dict, spec, prices: dict, wall_s: float,
                 cpi_profile: dict) -> dict:
    ok = [r for r in rows if r["error"] is None]
    info: dict = {"wall_s": round(wall_s, 2), "throughput_calls_per_s": round(len(ok) / wall_s, 4) if wall_s else None}
    usd_s = gpu_usd_per_s(prices, spec.gpu) if spec.provider == "modal" else None
    if usd_s:
        usd_s *= int(spec.meta.get("gpu_count", 1) or 1)
    if usd_s and info["throughput_calls_per_s"]:
        # Self-hosted: one GPU billed per second, shared by the calls in flight at the bench concurrency.
        per_call = usd_s / info["throughput_calls_per_s"]
        for r in ok:
            r["cost_usd"] = per_call
        metrics["cost_per_call_usd"] = round(per_call, 8)
        for t in per_task:
            per_task[t]["cost_per_call_usd"] = round(per_call, 8)
        info["cost_basis"] = (f"self-hosted: {spec.meta.get('gpu_count', 1)}x {spec.gpu} at {round(usd_s, 6)} USD/s "
                              f"divided by measured throughput {info['throughput_calls_per_s']} calls/s")
    elif spec.provider == "modal":
        info["cost_basis"] = "self-hosted: GPU type unknown in serve/endpoints.json, no cost"
    elif spec.provider == "oracle":
        info["cost_basis"] = "none"
    else:
        info["cost_basis"] = f"token counts x list price '{spec.price_key}' in bench/prices.json"
    cpi_profile, source = incident_profile(cpi_profile)
    cpi = 0.0
    used, missing = {}, []
    for t, k in cpi_profile.items():
        c = per_task.get(t, {}).get("cost_per_call_usd")
        if c is None:
            missing.append(t)
            continue
        cpi += k * c
        used[t] = k
    # An incident needs every task; a set without some task (test_mayday, test_noisy) reports cost per call only.
    metrics["cost_per_incident_usd"] = round(cpi, 8) if used and not missing else None
    info["incident_profile_source"] = source
    if missing:
        info["cost_per_incident_note"] = "not computed: this set has no " + ", ".join(missing)
    metrics["cost_per_1k_calls_usd"] = round(metrics["cost_per_call_usd"] * 1000, 4) \
        if metrics.get("cost_per_call_usd") is not None else None
    info["calls_per_incident"] = used
    return info


async def warmup_burst(client: Client, tasks: set[str], rounds: int, concurrency: int) -> dict:
    """Untimed burst at the bench concurrency before timing: a scale-to-zero endpoint that just woke up is slow on
    its first batched requests (kernel JIT for new batch shapes), so one warm-up call is not enough. Prompts come
    from the smoke set (not a test set), round-robin over the tasks this run measures; outputs are discarded."""
    smoke, _ = load_set("smoke")
    pool = [e for e in smoke if e["meta"]["task"] in tasks] or smoke
    by_t: dict[str, list[dict]] = defaultdict(list)
    for e in pool:
        by_t[e["meta"]["task"]].append(e)
    rr = [x for grp in itertools.zip_longest(*by_t.values()) for x in grp if x is not None]
    n = max(0, rounds) * concurrency
    if not rr or n == 0:
        return {"burst_calls": 0}
    burst = [rr[i % len(rr)] for i in range(n)]
    t0 = time.perf_counter()
    res = await asyncio.gather(*(client.chat(e["_prompt"], truth=e["meta"]["truth"]) for e in burst))
    lat = sorted(r["latency_s"] for r in res if r.get("latency_s") is not None)
    return {"burst_calls": n, "burst_concurrency": concurrency, "burst_s": round(time.perf_counter() - t0, 2),
            "burst_errors": sum(1 for r in res if r["error"]),
            "burst_latency_max_s": round(lat[-1], 3) if lat else None,
            "burst_source": "bench/sets/smoke prompts, not scored", "burst_tasks": sorted(by_t)}


async def main_async(args) -> int:
    reg = registry()
    model_ids = [m.strip() for m in args.models.split(",") if m.strip()]
    set_names = [s.strip() for s in args.sets.split(",") if s.strip()]
    unknown = [m for m in model_ids if m not in reg]
    if unknown:
        print(f"unknown models: {unknown}. Known: {sorted(reg)}")
        return 2
    prices = load_prices()
    task_filter = {scoring._task_name(t.strip()) for t in (args.tasks or "").split(",") if t.strip()}
    sets: dict[str, tuple[list[dict], list[str], dict]] = {}
    n_available: dict[str, int] = {}
    full_sha: dict[str, str | None] = {}
    for s in set_names:
        exs, files = load_set(s)
        if not exs:
            print(f"[skip] set {s}: no examples found ({SET_SOURCES.get(s, [s])})")
            continue
        profile = calls_per_incident(exs)
        n_available[s] = len(exs)
        full_sha[s] = set_sha(exs)
        pool = [e for e in exs if not task_filter or e["meta"]["task"] in task_filter]
        if not pool:
            print(f"[skip] set {s}: no examples of tasks {sorted(task_filter)}")
            continue
        sets[s] = (sample(pool, args.n, args.seed), files, profile)
        tc = Counter(e["meta"]["task"] for e in sets[s][0])
        print(f"[set] {s}: {len(sets[s][0])} examples {dict(tc)} from {len(files)} file(s)")
    if args.dry:
        return 0

    if args.fresh:
        with locked_results(args.results) as cur:
            cur["runs"], cur["sets"] = {}, {}
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    command = "uv run --project bench python bench/run.py " + " ".join(shlex.quote(a) for a in sys.argv[1:])

    for mid in model_ids:
        spec = reg[mid]
        client = Client(spec, concurrency=args.concurrency, timeout=args.timeout)
        ok, why = client.available()
        if not ok:
            print(f"[skip] {mid}: {why}")
            continue
        async with client:
            await client.resolve_model()
            if not args.no_warmup:
                wok, wsec, werr = await client.warmup(timeout=args.warmup_timeout)
                print(f"[warmup] {mid}: {'ok' if wok else 'FAILED ' + werr} in {wsec:.1f}s")
                if not wok:
                    continue
                warm_info = {"first_call_s": round(wsec, 2)}
                if args.warmup_burst > 0 and spec.provider != "oracle":
                    run_tasks = {e["meta"]["task"] for (exs, _f, _p) in sets.values() for e in exs}
                    warm_info.update(await warmup_burst(client, run_tasks, args.warmup_burst, args.concurrency))
                    print(f"[warmup] {mid}: untimed burst {warm_info}", flush=True)
            else:
                warm_info = {"skipped": True}
            for s, (exs, files, profile) in sets.items():
                started = datetime.now(timezone.utc).isoformat(timespec="seconds")
                rows, wall = await run_model_set(client, s, exs, prices)
                metrics = aggregate(rows)
                per_task = {t: aggregate([r for r in rows if r["task"] == t])
                            for t in scoring.TASKS if any(r["task"] == t for r in rows)}
                info = finish_costs(rows, metrics, per_task, spec, prices, wall, profile)
                raw_path = RAW_DIR / f"{mid}_{s}.jsonl"
                with open(raw_path, "w") as fh:
                    for r in rows:
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                key = f"{mid}|{s}"
                entry = {
                    "model": mid, "set": s, "metrics": metrics, "per_task": per_task,
                    "model_info": spec.public(),
                    "run": {"started": started, "concurrency": args.concurrency, "n_per_task": args.n,
                            "seed": args.seed, "resolved_model": client.resolved_model,
                            "dropped_params": sorted(client.dropped), "command": command,
                            "raw": str(raw_path.relative_to(ROOT)), "set_sha": full_sha[s],
                            "examples_sha": set_sha(exs), "tasks": sorted(task_filter) or None,
                            "warmup": warm_info, **info},
                }
                set_info = {"files": [str(Path(f).relative_to(ROOT)) for f in files],
                            "n_available": n_available[s], "calls_per_incident": profile,
                            "description": SET_NOTES.get(s, "")}
                # results.json is the file the /bench page syncs: every run lands there, whatever --results says.
                targets = [Path(args.results)]
                if Path(args.results).resolve() != RESULTS.resolve():
                    targets.append(RESULTS)
                for target in targets:
                    with locked_results(target) as cur:
                        cur["runs"][key] = entry
                        cur["sets"][s] = set_info
                        cur.get("stale_runs", {}).pop(key, None)
                m = metrics
                print(f"[done] {mid:24s} {s:12s} n={m['n_scored']}/{m['n']} f1={m['facts_f1']} "
                      f"json={m['json_valid']} fmt={m['format_ok']} unsafe={m['unsafe']} "
                      f"lunar={m['lunar_complete']} p50={m['latency_p50_s']}s p95={m['latency_p95_s']}s "
                      f"$/incident={m.get('cost_per_incident_usd')} dropped={sorted(client.dropped)}", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Fireground Bench runner")
    ap.add_argument("--models", default="", help="comma-separated registry ids (python bench/models.py --list)")
    ap.add_argument("--sets", default=None, help="comma-separated: smoke,test_unseen,test_mayday,test_real,"
                                                 "test_noisy or file globs (default smoke)")
    ap.add_argument("--n", type=int, default=0, help="max examples per task per set (0 = all)")
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=90.0, help="seconds per call")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--fresh", action="store_true", help="start a new results file instead of merging")
    ap.add_argument("--results", default=str(RESULTS),
                    help="results file (default bench/results/results.json); report.py merges results/results*.json")
    ap.add_argument("--tasks", default="", help="comma-separated tasks to keep from each set (default: all), e.g. "
                                                "FLASH_CALL,RADIO_LISTEN,RADIO_SPEAK for Seraph Flash")
    ap.add_argument("--no-warmup", action="store_true")
    ap.add_argument("--warmup-burst", type=int, default=2,
                    help="after the warm-up call, send this many rounds of --concurrency untimed calls (smoke-set "
                         "prompts) at the bench concurrency before timing (0 = off)")
    ap.add_argument("--warmup-timeout", type=float, default=900.0,
                    help="seconds to wait for a scale-to-zero endpoint to answer before skipping the model "
                         "(a cold Seraph 120B on 2x B200 can take more than 8 minutes)")
    ap.add_argument("--dry", action="store_true", help="load and sample the sets, call nothing")
    ap.add_argument("--rescore", action="store_true",
                    help="recompute scores from bench/results/raw with the current scorer (no model calls); "
                         "--models/--sets filter, default all")
    args = ap.parse_args()
    args.sets_given = args.sets is not None
    args.sets = args.sets or "smoke"
    if args.rescore:
        return rescore(args)
    if not args.models:
        ap.error("--models is required (unless --rescore)")
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
