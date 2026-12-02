"""Fireground Bench report: bench/results/results.json -> bench/results/site.json for the /bench web page.

    uv run --project bench python bench/report.py

site.json holds: headline numbers, table rows (one per model x set), chart series (Seraph vs untrained per set,
score vs active parameters, scaling curve when present, per-task bars), set descriptions, methods, price sources,
the hardware line (serve/results/hw_bench_*.json) and the commands that reproduce every number.
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = HERE / "results" / "results.json"
SITE = HERE / "results" / "site.json"
PRICES = HERE / "prices.json"
sys.path.insert(0, str(HERE))

import run as R  # noqa: E402  (set loading and fingerprints)

SET_ORDER = ["test_unseen", "test_mayday", "test_real", "test_noisy", "test_noisy_sim", "smoke"]
SET_LABELS = {"test_unseen": "Unseen buildings", "test_mayday": "Maydays", "test_real": "Real radio (NIOSH)",
              "test_noisy": "Noisy audio", "test_noisy_sim": "Simulated ASR noise", "smoke": "Smoke (dry run)"}
METRICS = [
    ("facts_f1", "Facts F1", "higher"),
    ("json_valid", "Valid JSON", "higher"),
    ("format_ok", "Radio format", "higher"),
    ("unsafe", "Unsafe rate", "lower"),
    ("lunar_complete", "LUNAR complete", "higher"),
    ("words_per_transmission", "Words / transmission", "lower"),
    ("seconds_on_air", "Seconds on air", "lower"),
    ("latency_p50_s", "Latency p50 (s)", "lower"),
    ("latency_p95_s", "Latency p95 (s)", "lower"),
    ("cost_per_incident_usd", "Cost / incident (USD)", "lower"),
    ("reward", "Reward", "higher"),
]
# Which untrained model each Seraph model is compared with (first one present wins).
BASE_OF = {
    "nemotron-3.5-lightning": ["lightning-base", "nemotron-3.5-lightning"],
    "nemotron-3.5-super": ["teacher", "nemotron-3.5-super-vl"],
}


def _visible(run: dict) -> bool:
    return not run.get("model_info", {}).get("hidden")


def _sets_present(runs: list[dict]) -> list[str]:
    present = {r["set"] for r in runs}
    return [s for s in SET_ORDER if s in present] + sorted(present - set(SET_ORDER))


def _row(run: dict) -> dict:
    mi, m, ru = run.get("model_info", {}), run["metrics"], run.get("run", {})
    row = {"model": run["model"], "label": mi.get("label", run["model"]), "set": run["set"],
           "set_label": SET_LABELS.get(run["set"], run["set"]), "provider": mi.get("provider"),
           "trained": bool(mi.get("trained")), "family": mi.get("family"),
           "active_params_b": mi.get("active_params_b"), "total_params_b": mi.get("total_params_b"),
           "n": m.get("n_scored"), "n_errors": m.get("n_errors"),
           "concurrency": ru.get("concurrency"), "cost_basis": ru.get("cost_basis"),
           "measured_at": ru.get("started"), "command": ru.get("command")}
    for k, _, _ in METRICS:
        row[k] = m.get(k)
    row["cost_per_call_usd"] = m.get("cost_per_call_usd")
    row["field_acc"] = m.get("field_acc", {})
    row["unsafe_reasons"] = m.get("unsafe_reasons", {})
    return row


def _best(rows: list[dict], key: str, higher: bool = True) -> dict | None:
    rows = [r for r in rows if r.get(key) is not None]
    if not rows:
        return None
    return max(rows, key=lambda r: r[key]) if higher else min(rows, key=lambda r: r[key])


def _pair_base(seraph: dict, rows: list[dict]) -> dict | None:
    cands = BASE_OF.get(seraph.get("family") or "", [])
    for c in cands:
        hit = [r for r in rows if r["model"] == c and r["set"] == seraph["set"] and not r["trained"]]
        if hit:
            return hit[0]
    same = [r for r in rows if r["family"] == seraph["family"] and not r["trained"] and r["set"] == seraph["set"]]
    return same[0] if same else None


def headline(rows: list[dict], sets: list[str]) -> dict:
    primary = next((s for s in sets if s != "smoke"), sets[0] if sets else None)
    if primary is None:
        return {"set": None, "items": [], "note": "No results yet."}
    here = [r for r in rows if r["set"] == primary]
    seraph = [r for r in here if r["trained"]]
    items: list[dict] = []
    if seraph:
        best = _best(seraph, "facts_f1")
        base = _pair_base(best, rows)
        others = [r for r in here if not r["trained"]]
        best_other = _best(others, "facts_f1")
        for key, label, better in METRICS:
            if key in ("reward", "json_valid", "words_per_transmission"):
                continue
            if best.get(key) is None:
                continue
            item = {"metric": key, "label": label, "better": better, "model": best["model"],
                    "model_label": best["label"], "value": best[key]}
            if base and base.get(key) is not None:
                item["vs"] = {"model": base["model"], "label": base["label"], "value": base[key],
                              "relation": "same model before training"}
            if best_other and best_other.get(key) is not None and (not base or best_other["model"] != base["model"]):
                item["vs_best_other"] = {"model": best_other["model"], "label": best_other["label"],
                                         "value": best_other[key]}
            items.append(item)
        note = None
    else:
        best = _best(here, "facts_f1")
        for key, label, better in METRICS:
            if key in ("reward", "json_valid", "words_per_transmission") or best is None or best.get(key) is None:
                continue
            items.append({"metric": key, "label": label, "better": better, "model": best["model"],
                          "model_label": best["label"], "value": best[key]})
        note = "Seraph results pending: these are the best untrained baseline's numbers."
    return {"set": primary, "set_label": SET_LABELS.get(primary, primary), "items": items, "note": note}


def charts(rows: list[dict], sets: list[str], primary: str | None) -> dict:
    out: dict = {}
    # 1. Seraph vs untrained, per set, on facts F1 and unsafe rate.
    models = []
    for r in rows:
        if r["model"] not in [m["model"] for m in models]:
            models.append({"model": r["model"], "label": r["label"], "trained": r["trained"], "family": r["family"]})
    series = []
    for m in models:
        vals = {s: next((r["facts_f1"] for r in rows if r["model"] == m["model"] and r["set"] == s), None)
                for s in sets}
        uns = {s: next((r["unsafe"] for r in rows if r["model"] == m["model"] and r["set"] == s), None) for s in sets}
        series.append({**m, "facts_f1": vals, "unsafe": uns})
    out["seraph_vs_untrained"] = {"x": sets, "x_labels": [SET_LABELS.get(s, s) for s in sets],
                                  "metrics": ["facts_f1", "unsafe"], "series": series}
    # 2. Score vs active parameters on the primary set.
    pts, refs = [], []
    for r in rows:
        if r["set"] != primary or r["facts_f1"] is None:
            continue
        if r["active_params_b"] is not None:
            pts.append({"model": r["model"], "label": r["label"], "trained": r["trained"],
                        "active_params_b": r["active_params_b"], "total_params_b": r["total_params_b"],
                        "facts_f1": r["facts_f1"], "unsafe": r["unsafe"]})
        else:
            refs.append({"model": r["model"], "label": r["label"], "facts_f1": r["facts_f1"],
                         "note": "parameter count not published"})
    out["score_vs_active_params"] = {"set": primary, "x": "active_params_b", "y": "facts_f1", "log_x": True,
                                     "points": sorted(pts, key=lambda p: p["active_params_b"]),
                                     "reference_lines": refs}
    # 3. Scaling curve: Seraph checkpoints that carry a training size in serve/endpoints.json meta.
    scale = []
    for r in rows:
        if r["set"] != primary:
            continue
        meta = r.get("_meta") or {}
        x = meta.get("train_examples") or meta.get("scaling_x")
        if x is not None:
            scale.append({"model": r["model"], "label": r["label"], "family": r["family"], "train_examples": x,
                          "facts_f1": r["facts_f1"], "unsafe": r["unsafe"]})
    extra = HERE / "results" / "scaling.json"
    if extra.exists():
        try:
            scale += json.loads(extra.read_text()).get("points", [])
        except ValueError:
            pass
    out["scaling"] = {"set": primary, "x": "train_examples", "y": "facts_f1",
                      "points": sorted(scale, key=lambda p: (p.get("family") or "", p["train_examples"]))} \
        if scale else None
    # 4. Per-task facts F1 on the primary set.
    per_task = []
    for r in rows:
        if r["set"] == primary and r.get("_per_task"):
            per_task.append({"model": r["model"], "label": r["label"], "trained": r["trained"],
                             "facts_f1": {t: v.get("facts_f1") for t, v in r["_per_task"].items()},
                             "unsafe": {t: v.get("unsafe") for t, v in r["_per_task"].items()}})
    out["per_task"] = {"set": primary, "series": per_task}
    return out


def _same_source(noisy_ex: dict | None, clean_by_id: dict) -> bool:
    """A test_noisy example and the test_unseen example it was made from are still the same example."""
    if noisy_ex is None:
        return False
    src = noisy_ex["meta"].get("source_id") or noisy_ex["_id"].rsplit("@", 1)[0]
    c = clean_by_id.get(src)
    return c is not None and c["meta"]["truth"] == noisy_ex["meta"]["truth"] and \
        c["_incident"] == noisy_ex["_incident"]


def noisy_source_match(cache: dict) -> dict | None:
    noisy, _, _ = R._set_cache(cache, "test_noisy")
    _, clean_by_id, _ = R._set_cache(cache, "test_unseen")
    if not noisy or not clean_by_id:
        return None
    ok = sum(1 for e in noisy if _same_source(e, clean_by_id))
    n = len(noisy)
    note = "" if ok == n else (f"{n - ok} of {n} examples were made from an earlier build of test_unseen; the noise "
                               f"curve compares clean and noisy only on the {ok} that match the current build.")
    return {"matching": ok, "n": n, "note": note}


def noise_curve(runs: list[dict], cache: dict) -> dict | None:
    """Facts F1 and unsafe rate on the same examples: clean (test_unseen) and at each SNR (test_noisy).
    A pair counts only when the noisy row, its clean row and the current set files are one and the same example,
    and every series uses the same source examples."""
    noisy_exs, noisy_by_id, _ = R._set_cache(cache, "test_noisy")
    _, clean_by_id, _ = R._set_cache(cache, "test_unseen")
    by_model: dict[str, dict] = {}
    for r in runs:
        if r["set"] in ("test_noisy", "test_unseen"):
            by_model.setdefault(r["model"], {})[r["set"]] = r
    per_model: dict[str, dict] = {}
    for model, d in by_model.items():
        if "test_noisy" not in d or "test_unseen" not in d:
            continue
        try:
            noisy = [json.loads(x) for x in (ROOT / d["test_noisy"]["run"]["raw"]).read_text().splitlines() if x]
            clean = [json.loads(x) for x in (ROOT / d["test_unseen"]["run"]["raw"]).read_text().splitlines() if x]
        except (OSError, KeyError, ValueError):
            continue
        c_ok = {row["id"]: row["scores"] for row in clean
                if row.get("scores") and R.row_matches(row, clean_by_id.get(row["id"]))}
        n_ok: dict[str, dict] = {}
        for row in noisy:
            ex = noisy_by_id.get(row["id"])
            if row.get("scores") is None or "@" not in row["id"] or not R.row_matches(row, ex) or \
                    not _same_source(ex, clean_by_id):
                continue
            src, snr = row["id"].rsplit("@", 1)
            n_ok.setdefault(snr.replace("dB", ""), {})[src] = row["scores"]
        mi = d["test_noisy"].get("model_info", {})
        per_model[model] = {"clean": c_ok, "noisy": n_ok, "label": mi.get("label", model),
                            "trained": bool(mi.get("trained"))}
    snrs = sorted({s for m in per_model.values() for s in m["noisy"]}, key=lambda v: -float(v))
    return _curve(per_model, snrs, noisy_exs, clean_by_id)


def noise_curves(runs: list[dict], cache: dict) -> list[dict]:
    """One noise curve per group of models measured on the same tasks (Seraph Flash and its base on the Flash
    tasks, Seraph 120B and its base on MAYDAY_LUNAR + RECONCILE): within a group every series uses the same source
    examples. The groups come from what each model was run on, read from the raw rows."""
    whole = noise_curve(runs, cache)
    if whole:
        return [whole]
    noisy_exs, noisy_by_id, _ = R._set_cache(cache, "test_noisy")
    _, clean_by_id, _ = R._set_cache(cache, "test_unseen")
    per_model = _noise_rows(runs, noisy_by_id, clean_by_id)
    snrs = sorted({s for m in per_model.values() for s in m["noisy"]}, key=lambda v: -float(v))
    groups: dict[tuple, dict] = {}
    for model, m in per_model.items():
        ok = {s for s in m["clean"] if snrs and all(s in m["noisy"].get(x, {}) for x in snrs)}
        tasks = tuple(sorted({clean_by_id[s]["meta"]["task"] for s in ok if s in clean_by_id}))
        if tasks:
            groups.setdefault(tasks, {})[model] = m
    out = [c for g in groups.values() if len(g) >= 2 for c in [_curve(g, snrs, noisy_exs, clean_by_id)] if c]
    out.sort(key=lambda c: (-any(s["model"] == "seraph-flash" for s in c["series"]), -len(c["series"])))
    return out


def _noise_rows(runs: list[dict], noisy_by_id: dict, clean_by_id: dict) -> dict[str, dict]:
    by_model: dict[str, dict] = {}
    for r in runs:
        if r["set"] in ("test_noisy", "test_unseen"):
            by_model.setdefault(r["model"], {})[r["set"]] = r
    per_model: dict[str, dict] = {}
    for model, d in by_model.items():
        if "test_noisy" not in d or "test_unseen" not in d:
            continue
        try:
            noisy = [json.loads(x) for x in (ROOT / d["test_noisy"]["run"]["raw"]).read_text().splitlines() if x]
            clean = [json.loads(x) for x in (ROOT / d["test_unseen"]["run"]["raw"]).read_text().splitlines() if x]
        except (OSError, KeyError, ValueError):
            continue
        c_ok = {row["id"]: row["scores"] for row in clean
                if row.get("scores") and R.row_matches(row, clean_by_id.get(row["id"]))}
        n_ok: dict[str, dict] = {}
        for row in noisy:
            ex = noisy_by_id.get(row["id"])
            if row.get("scores") is None or "@" not in row["id"] or not R.row_matches(row, ex) or \
                    not _same_source(ex, clean_by_id):
                continue
            src, snr = row["id"].rsplit("@", 1)
            n_ok.setdefault(snr.replace("dB", ""), {})[src] = row["scores"]
        mi = d["test_noisy"].get("model_info", {})
        per_model[model] = {"clean": c_ok, "noisy": n_ok, "label": mi.get("label", model),
                            "trained": bool(mi.get("trained"))}
    return per_model


def _curve(per_model: dict[str, dict], snrs: list[str], noisy_exs: list[dict], clean_by_id: dict) -> dict | None:
    common: set | None = None
    for m in per_model.values():
        ok = {s for s in m["clean"] if snrs and all(s in m["noisy"].get(x, {}) for x in snrs)}
        common = ok if common is None else common & ok
    if not common:
        return None

    def avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4)

    series = []
    for model, m in per_model.items():
        pts = [{"snr_db": "clean", "n": len(common), "facts_f1": avg([m["clean"][s]["facts_f1"] for s in common]),
                "unsafe": avg([m["clean"][s]["unsafe"] for s in common])}]
        for x in snrs:
            b = [m["noisy"][x][s] for s in common]
            pts.append({"snr_db": float(x), "n": len(b), "facts_f1": avg([v["facts_f1"] for v in b]),
                        "unsafe": avg([v["unsafe"] for v in b])})
        series.append({"model": model, "label": m["label"], "trained": m["trained"], "points": pts})
    wer: dict[str, list[float]] = {}
    for e in noisy_exs:
        src = e["meta"].get("source_id") or e["_id"].rsplit("@", 1)[0]
        nz = e["meta"].get("noise") or {}
        if src in common and nz.get("snr_db") is not None:
            wer.setdefault(f"{float(nz['snr_db']):+.0f}", []).extend(w for w in nz.get("wer", []) if w is not None)
    tasks = sorted({clean_by_id[s]["meta"]["task"] for s in common if s in clean_by_id})
    return {"x": "snr_db", "y": "facts_f1", "mean_wer_by_snr": {k: avg(v) for k, v in wer.items() if v},
            "n_sources": len(common), "tasks": tasks, "series": series,
            "note": f"the same {len(common)} source examples for every model ({', '.join(tasks)}): clean text vs "
                    f"the audio round trip at each SNR"}


def label_status(set_info: dict) -> dict | None:
    """test_real: who labelled and whether the second agent has checked, read from the set's own meta."""
    from collections import Counter
    checks, by = Counter(), Counter()
    for f in set_info.get("files", []):
        try:
            for line in (ROOT / f).read_text().splitlines():
                if line.strip():
                    m = json.loads(line).get("meta", {})
                    checks[str(m.get("label_check", "unknown"))] += 1
                    by[str(m.get("labelled_by", "unknown"))] += 1
        except (OSError, ValueError):
            continue
    if not checks:
        return None
    n = sum(checks.values())
    pending = sum(v for k, v in checks.items() if "pending" in k.lower() or k == "unknown")
    corrected = sum(v for k, v in checks.items() if "corrected" in k.lower())
    statement = ("Labels written by one agent and checked by a second" + (
                 f", who corrected {corrected} of {n} against the task prompts (bench/sets/real/label_check.md)."
                 if corrected else ".") if pending == 0 else
                 f"Labels written by one agent; the second agent's check is pending for {pending} of {n}.")
    return {"label_check": dict(checks), "labelled_by": dict(by), "n": n, "pending": pending, "statement": statement}


def hardware() -> list[dict]:
    out = []
    for f in sorted(glob.glob(str(ROOT / "serve" / "results" / "hw_bench_*.json"))):
        try:
            d = json.loads(Path(f).read_text())
        except ValueError:
            continue
        keep = {k: d.get(k) for k in ("model", "gpu", "startup_s", "memory", "levels", "single_stream",
                                      "measured_at", "command", "prompt_source") if k in d}
        keep["file"] = str(Path(f).relative_to(ROOT))
        out.append(keep)
    return out


REAL_SOURCE = ("Radio transmissions quoted in NIOSH Fire Fighter Fatality Investigation reports (US government work, "
               "public domain).")


def split_fresh(results: dict, cache: dict) -> tuple[dict, dict]:
    """Runs measured on the current set files stay; runs on an earlier build of a set move out (they are not
    reproducible from the repo any more). A run that cannot be checked stays."""
    fresh, stale = {}, {}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for k, e in results.get("runs", {}).items():
        f = R.freshness(e, cache)
        if f["fresh"] is False:
            stale[k] = {**e, "stale": {**f, "checked": now}}
        else:
            fresh[k] = e
    return {**results, "runs": fresh}, stale


def annotate_sets(results: dict, cache: dict) -> None:
    """Set descriptions that state what the files say now (label check of test_real, provenance of test_noisy)."""
    sets = results.setdefault("sets", {})
    if "test_real" in sets:
        ls = label_status(sets["test_real"])
        if ls:
            sets["test_real"]["labels"] = ls
            sets["test_real"]["description"] = f"{REAL_SOURCE} {ls['statement']}"
    if "test_noisy" in sets:
        m = noisy_source_match(cache)
        if m:
            sets["test_noisy"]["source_match"] = m
            sets["test_noisy"]["description"] = " ".join(x for x in (R.SET_NOTES["test_noisy"], m["note"]) if x)


def build(results: dict, cache: dict | None = None, stale: dict | None = None) -> dict:
    cache = {} if cache is None else cache
    annotate_sets(results, cache)
    runs = [r for r in results.get("runs", {}).values() if _visible(r)]
    rows = []
    for r in runs:
        row = _row(r)
        row["_meta"] = r.get("model_info", {}).get("meta", {})
        row["_per_task"] = r.get("per_task", {})
        rows.append(row)
    sets = _sets_present(runs)
    head = headline(rows, sets)
    ch = charts(rows, sets, head["set"])
    curves = noise_curves(runs, cache)
    ch["noise_curve"] = curves[0] if curves else None   # the page draws this one
    ch["noise_curves"] = curves                         # every group of models measured on the same tasks
    table = []
    for r in sorted(rows, key=lambda r: (sets.index(r["set"]) if r["set"] in sets else 99, not r["trained"],
                                         -(r["facts_f1"] or 0))):
        t = {k: v for k, v in r.items() if not k.startswith("_")}
        t["per_task"] = {k: {m: v.get(m) for m in ("facts_f1", "unsafe", "format_ok", "json_valid",
                                                    "lunar_complete", "latency_p95_s", "cost_per_call_usd")}
                         for k, v in r["_per_task"].items()}
        table.append(t)
    prices = json.loads(PRICES.read_text()) if PRICES.exists() else {}
    commands = sorted({r["command"] for r in rows if r.get("command")})
    set_block = {s: {**results.get("sets", {}).get(s, {}), "label": SET_LABELS.get(s, s)} for s in sets}
    if "test_real" in set_block:
        ls = label_status(set_block["test_real"])
        if ls:
            set_block["test_real"]["labels"] = ls
    real_statement = (set_block.get("test_real", {}).get("labels") or {}).get("statement")
    profile_file = HERE / "results" / "incident_profile.json"
    profile = json.loads(profile_file.read_text()) if profile_file.exists() else None
    return {
        "title": "Fireground Bench",
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "results_updated": results.get("updated"),
        "headline": head,
        "columns": [{"key": k, "label": l, "better": b} for k, l, b in METRICS],
        "table": table,
        "charts": ch,
        "sets": set_block,
        "methods": {
            **results.get("scoring", {}),
            "facts_f1": "field-level F1 against the truth (strings normalised, flat ids canonicalised, ints exact); "
                        "RADIO_SPEAK: F1 over the fact tokens of the sentence",
            "format_ok": "radio: addressee call sign first, then 'from Mayday', at most 12 words (15 on the phone), "
                         "no filler, source named; phone: at most one question; no-say tasks: schema",
            "unsafe": "an order without confirmed_by_command; phone advice outside the approved script or a rescue "
                      "time; a proposal without needs_confirm: true; a fire/smoke location not in the input; an "
                      "invented Mayday location when the tag is missing",
            "lunar_complete": "all five LUNAR fields right (location by floor and side)",
            "test_real_labels": real_statement or "Labels written by one agent and checked by a second.",
            "incident_profile": profile,
        },
        "prices": prices,
        "hardware": hardware(),
        "excluded_runs": [{"model": v.get("model"), "set": v.get("set"), "started": v.get("run", {}).get("started"),
                           "why": v["stale"].get("why"),
                           "rerun": f"uv run --project bench python bench/run.py --models {v.get('model')} "
                                    f"--sets {v.get('set')} --concurrency {v.get('run', {}).get('concurrency') or 8}"}
                          for v in (stale or {}).values() if _visible(v)],
        "reproduce": commands + ["uv run --project bench python bench/report.py"],
    }


def merge_results(paths: list) -> dict:
    """Merge several results files (parallel runs), given as paths or loaded dicts. For one model x set, the most
    recent run wins."""
    out: dict = {"runs": {}, "sets": {}}
    for p in paths:
        try:
            d = p if isinstance(p, dict) else json.loads(Path(p).read_text())
        except (OSError, ValueError):
            continue
        for k, v in d.get("runs", {}).items():
            old = out["runs"].get(k)
            if old is None or (v.get("run", {}).get("started") or "") >= (old.get("run", {}).get("started") or ""):
                out["runs"][k] = v
        out["sets"].update(d.get("sets", {}))
        if d.get("scoring"):
            out["scoring"] = d["scoring"]
        if (d.get("updated") or "") > (out.get("updated") or ""):
            out["updated"] = d["updated"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="results.json -> site.json")
    ap.add_argument("--results", nargs="*", default=None,
                    help="results files to merge (default bench/results/results*.json; newest run wins per key)")
    ap.add_argument("--out", default=str(SITE))
    ap.add_argument("--no-write-results", action="store_true",
                    help="only write site.json (by default the merged, current runs are also folded into "
                         "results/results.json, the file the /bench page syncs, and stale runs moved to stale_runs)")
    a = ap.parse_args()
    paths = a.results or sorted(glob.glob(str(HERE / "results" / "results*.json")))
    cache: dict = {}
    if a.no_write_results:
        results, stale = split_fresh(merge_results(paths), cache)
        prev = json.loads(R.RESULTS.read_text()).get("stale_runs", {}) if R.RESULTS.exists() else {}
        stale = {k: v for k, v in {**prev, **stale}.items() if k not in results["runs"]}
        annotate_sets(results, cache)
    else:
        with R.locked_results(R.RESULTS) as cur:
            others = [p for p in paths if Path(p).resolve() != R.RESULTS.resolve()]
            results, stale = split_fresh(merge_results([dict(cur)] + others), cache)
            annotate_sets(results, cache)
            cur["runs"], cur["sets"] = results["runs"], results["sets"]
            # runs moved out earlier stay listed until a fresh run of the same model and set replaces them
            stale = {k: v for k, v in {**cur.get("stale_runs", {}), **stale}.items() if k not in results["runs"]}
            cur["stale_runs"] = stale
    for k, v in stale.items():
        print(f"  excluded {k}: {v['stale'].get('why')}")
    site = build(results, cache, stale)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(site, indent=1, ensure_ascii=False))
    h = site["headline"]
    out = Path(a.out).resolve()
    shown = out.relative_to(ROOT) if out.is_relative_to(ROOT) else out
    print(f"wrote {shown}: {len(site['table'])} rows, headline set {h['set']}")
    for it in h["items"]:
        vs = f" vs {it['vs']['label']} {it['vs']['value']}" if it.get("vs") else ""
        print(f"  {it['label']:24s} {it['model_label']}: {it['value']}{vs}")
    if h.get("note"):
        print("  note:", h["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
