"""Build the Mayday datasets.

  uv run python build.py --n-incidents 2000 --verbalizer template --splits train,test_unseen,test_mayday
  uv run python build.py --verbalizer teacher --splits test_unseen --teacher-limit 200

Writes data/out/<split>_<task>.jsonl (teacher runs write to data/out/teacher/).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

import generator as G
import verbalize as V

OUT = G.ROOT / "out"
TRAIN_MIX = {"FLASH_CALL": 0.35, "RADIO_LISTEN": 0.30, "RADIO_SPEAK": 0.15, "MAYDAY_LUNAR": 0.10, "RECONCILE": 0.10}
TEST_UNSEEN = {"FLASH_CALL": 300, "RADIO_LISTEN": 300, "RADIO_SPEAK": 150, "MAYDAY_LUNAR": 100, "RECONCILE": 150}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def candidates(inc: G.Incident) -> dict:
    out = {}
    for t in G.TASKS:
        rng = random.Random(f"cands|{t}|{inc.id}")
        out[t] = G.BUILDERS[t](inc, rng)
    return out


def select(pools: list, quotas: dict, seed: str) -> dict:
    """Round-robin over incidents so every incident contributes before any gives a second example."""
    rng = random.Random(f"select|{seed}")
    chosen = {}
    seen = set()
    for t, q in quotas.items():
        lists = []
        for p in pools:
            uniq = []
            for e in p.get(t, []):
                key = (t, e["user_tpl"], json.dumps(e["truth"], sort_keys=True), tuple(u.clean for u in e["utts"]))
                if key not in seen:
                    seen.add(key)
                    uniq.append(e)
            if uniq:
                lists.append(uniq)
        for l in lists:
            rng.shuffle(l)
        rng.shuffle(lists)
        got = []
        while len(got) < q and any(lists):
            for l in lists:
                if l and len(got) < q:
                    got.append(l.pop())
        if len(got) < q:
            log(f"warning: {t} quota {q}, only {len(got)} candidates")
        chosen[t] = got
    return chosen


def make_train(n_incidents: int, per_incident: float) -> dict:
    rng = random.Random("train-incidents")
    pools = []
    for i in range(n_incidents):
        bld = G.gen_building(G.train_layout_seed(rng))
        inc = G.gen_incident(bld, seed=i, split="train")
        pools.append(candidates(inc))
    total = round(n_incidents * per_incident)
    quotas = {t: round(total * f) for t, f in TRAIN_MIX.items()}
    return select(pools, quotas, "train")


def heldout_building(i: int, tuwien: G.Building, p_tuwien: float, rng: random.Random) -> G.Building:
    if rng.random() < p_tuwien:
        return tuwien
    return G.gen_building(G.HELDOUT_LAYOUT_SEEDS[i % len(G.HELDOUT_LAYOUT_SEEDS)], heldout=True)


def make_test_unseen(n_incidents: int = 160) -> dict:
    rng = random.Random("test_unseen-incidents")
    tuw = G.load_tuwien()
    pools = []
    for i in range(n_incidents):
        bld = heldout_building(i, tuw, 0.4, rng)
        inc = G.gen_incident(bld, seed=10_000 + i, split="test_unseen")
        pools.append(candidates(inc))
    return select(pools, TEST_UNSEEN, "test_unseen")


def make_test_mayday(n: int = 100) -> dict:
    rng = random.Random("test_mayday-incidents")
    tuw = G.load_tuwien()
    pools = []
    for i in range(n):
        bld = heldout_building(i, tuw, 0.4, rng)
        inc = G.gen_incident(bld, seed=20_000 + i, split="test_mayday", force_mayday=True)
        r = random.Random(f"cands|MAYDAY_LUNAR|{inc.id}")
        pools.append({"MAYDAY_LUNAR": G.lunar_candidates(inc, r, n_variants=1)})
    return select(pools, {"MAYDAY_LUNAR": n}, "test_mayday")


# ---------------------------------------------------------------------------------------------
def check_candidate(e: dict) -> list:
    """Label/text consistency checks on clean template text (before noise)."""
    errs = []
    t, truth = e["task"], e["truth"]
    clean = " ".join(u.clean for u in e["utts"])
    facts = [(s, k) for u in e["utts"] for s, k in u.facts]
    flats_txt = {s for s, k in facts if k == "flat"}
    if t == "RADIO_LISTEN":
        for u in truth["updates"]:
            if u["type"] == "flat" and u["flat"] not in flats_txt:
                errs.append(f"flat {u['flat']} not in transmission")
            if u["type"] == "crew" and u["unit"] not in clean:
                errs.append(f"unit {u['unit']} not in transmission")
        if truth["mayday"] != ("Mayday Mayday Mayday" in clean):
            errs.append("mayday flag vs text")
        if truth["hazard"] and truth["hazard"]["what"] not in clean:
            errs.append("hazard not in text")
    if t == "FLASH_CALL":
        f = truth["facts"]
        if f["flat"] and f["flat"] not in e["user_tpl"] and f["flat"] not in flats_txt:
            errs.append("flat not stated")
        if len(truth["say"].split()) > 15:
            errs.append("say > 15 words")
    if t in ("RADIO_SPEAK", "MAYDAY_LUNAR"):
        if G.count_words(truth["say"]) > 12:
            errs.append("say > 12 words")
    if t == "MAYDAY_LUNAR":
        L = truth["lunar"]
        if L["name"] != "unknown" and L["name"] not in clean and L["name"] not in e["user_tpl"]:
            errs.append("name not in input")
    if t in ("RECONCILE", "MAYDAY_LUNAR"):
        props = truth.get("proposals") or [truth.get("proposal")]
        if any(p and p.get("needs_confirm") is not True for p in props):
            errs.append("proposal without needs_confirm")
    return errs


def write_split(split: str, chosen: dict, out_dir: Path, texts_for=None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    bad = 0
    for t, exs in chosen.items():
        path = out_dir / f"{split}_{t}.jsonl"
        with path.open("w") as fh:
            for e in exs:
                errs = check_candidate(e)
                if errs:
                    bad += 1
                    log(f"drop {t} {e['inc'].id}: {errs}")
                    continue
                texts = texts_for(e) if texts_for else None
                rec = G.assemble(e, texts)
                rec["meta"]["split"] = split
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                counts[t] = counts.get(t, 0) + 1
        log(f"wrote {path} ({counts.get(t, 0)})")
    if bad:
        log(f"{split}: dropped {bad} candidates that failed checks")
    return counts


TF_SAMPLE_MAX = 500          # SPEC 0: Token Factory is only for a teacher sample of at most 500 examples


def run_teacher(chosen_by_split: dict, limit: int, concurrency: int, endpoint: str = "auto") -> dict | None:
    n_split = [sum(1 for exs in chosen.values() for e in exs if e["utts"]) for chosen in chosen_by_split.values()]
    n_ex = sum(min(limit, n) if limit else n for n in n_split)          # the limit applies per split
    if endpoint == "auto":
        endpoint = "token_factory" if n_ex <= TF_SAMPLE_MAX else "modal"
    if endpoint == "token_factory" and n_ex > TF_SAMPLE_MAX:
        raise SystemExit(f"teacher: {n_ex} examples is more than the Token Factory sample ({TF_SAMPLE_MAX}, SPEC 0); "
                         f"use --teacher-endpoint modal for the full pass")
    log(f"teacher: {n_ex} examples, endpoint {endpoint}")
    ep = V.resolve_teacher(log=log, prefer=endpoint)
    if not ep:
        log(f"teacher: no {endpoint} endpoint reachable (NEBIUS_API_KEY for Token Factory; serve/endpoints.json "
            f"teacher + MAYDAY_SERVE_TOKEN for Modal); skipping teacher pass")
        return None
    sub = {}
    rng = random.Random("teacher-subset")
    for split, chosen in chosen_by_split.items():
        flat = [(t, e) for t, exs in chosen.items() for e in exs if e["utts"]]
        rng.shuffle(flat)
        flat = flat[:limit] if limit else flat
        sub[split] = {}
        for t, e in flat:
            sub[split].setdefault(t, []).append(e)
    utts = [u for s in sub.values() for exs in s.values() for e in exs for u in e["utts"]]
    cache_path = OUT / "teacher" / "teacher_cache.jsonl"
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache = asyncio.run(V.teacher_rewrite(utts, ep, cache_path, concurrency=concurrency, log=log))
    keys = {u.key() for u in utts}
    recs = [cache[k] for k in keys if k in cache]
    n_ok = sum(1 for r in recs if r["ok"])
    n_err = sum(1 for r in recs if not r["out"])
    n_drift = len(recs) - n_ok - n_err
    stats = {"endpoint": ep["name"], "model": ep["model"], "utterances": len(recs), "accepted": n_ok,
             "rejected_drift": n_drift, "errors": n_err,
             "drift_rejection_rate": round(n_drift / max(1, len(recs) - n_err), 4)}
    reasons = Counter(r["reason"].split(" ")[0] for r in recs if r["out"] and not r["ok"])
    stats["drift_reasons"] = dict(reasons.most_common())

    def texts_for(e):
        out = []
        for u in e["utts"]:
            r = cache.get(u.key())
            out.append(V.realize(u, r["out"]) if r and r["ok"] else V.realize(u))
        return out

    counts = {}
    for split, chosen in sub.items():
        counts[split] = write_split(split, chosen, OUT / "teacher", texts_for)
    stats["counts"] = counts
    (OUT / "teacher" / "teacher_stats.json").write_text(json.dumps(stats, indent=2))
    log(json.dumps(stats, indent=2))
    return stats


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n-incidents", type=int, default=2000, help="train incidents (about 10 examples each)")
    ap.add_argument("--per-incident", type=float, default=10.0, help="train examples per incident")
    ap.add_argument("--verbalizer", choices=["template", "teacher"], default="template")
    ap.add_argument("--splits", default="train,test_unseen,test_mayday")
    ap.add_argument("--test-incidents", type=int, default=160)
    ap.add_argument("--mayday-n", type=int, default=100)
    ap.add_argument("--teacher-limit", type=int, default=200, help="examples rewritten by the teacher (0 = all)")
    ap.add_argument("--teacher-endpoint", choices=["auto", "token_factory", "modal"], default="auto",
                    help=f"auto = Token Factory up to {TF_SAMPLE_MAX} examples, else the Modal teacher "
                         f"(serve/endpoints.json); Token Factory never takes more than {TF_SAMPLE_MAX}")
    ap.add_argument("--concurrency", type=int, default=64)
    a = ap.parse_args()
    t0 = time.time()
    splits = [s.strip() for s in a.splits.split(",") if s.strip()]
    chosen = {}
    for s in splits:
        if s == "train":
            chosen[s] = make_train(a.n_incidents, a.per_incident)
        elif s == "test_unseen":
            chosen[s] = make_test_unseen(a.test_incidents)
        elif s == "test_mayday":
            chosen[s] = make_test_mayday(a.mayday_n)
        else:
            raise SystemExit(f"unknown split {s}")
        log(f"{s}: selected " + ", ".join(f"{t}={len(v)}" for t, v in chosen[s].items()) + f" ({time.time() - t0:.0f}s)")
    manifest = {"built_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "verbalizer": a.verbalizer, "args": vars(a),
                "heldout_layout_seeds": [G.HELDOUT_LAYOUT_SEEDS[0], G.HELDOUT_LAYOUT_SEEDS[-1]], "counts": {}}
    if a.verbalizer == "template":
        for s in splits:
            manifest["counts"][s] = write_split(s, chosen[s], OUT)
        (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    else:
        stats = run_teacher(chosen, a.teacher_limit, a.concurrency, a.teacher_endpoint)
        manifest["teacher"] = stats
    log(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
