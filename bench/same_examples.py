"""Same-example comparison: every model scored on exactly the same examples, per set and task.

    uv run --project bench python bench/same_examples.py            # -> bench/results/same_examples.json

The bench runs some models on a whole set and others on a seeded sample (Token Factory credits are scarce), and
Seraph Flash / Seraph 120B each on their own tasks. Averages over different example lists are not directly
comparable, so this script takes, for each set and task, the example ids that every model measured on it has in
common (from bench/results/raw/<model>_<set>.jsonl, rows whose example fingerprint still matches the set file) and
averages the per-example scores on that common list only. No model is called.
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run as R  # noqa: E402

OUT = HERE / "results" / "same_examples.json"
METRICS = ("facts_f1", "json_valid", "format_ok", "unsafe", "lunar_complete")


def main() -> int:
    results = json.loads(R.RESULTS.read_text())
    cache: dict = {}
    by_set_task: dict = defaultdict(dict)  # (set, task) -> model -> {id: scores}
    for key, e in sorted(results.get("runs", {}).items()):
        model, s = e["model"], e["set"]
        if model == "oracle" or s in ("smoke",) or not e.get("run", {}).get("raw"):
            continue
        if R.freshness(e, cache).get("fresh") is False:
            continue
        raw = R.ROOT / e["run"]["raw"]
        if not raw.exists():
            continue
        _, ex_by_id, _ = R._set_cache(cache, s)
        for line in raw.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("scores") is None or not R.row_matches(r, ex_by_id.get(r["id"])):
                continue
            by_set_task[(s, r["task"])].setdefault(model, {})[r["id"]] = r["scores"]
    out = {"note": __doc__.strip().splitlines()[0], "command": "uv run --project bench python bench/same_examples.py",
           "tables": []}
    for (s, task), models in sorted(by_set_task.items()):
        if len(models) < 2:
            continue
        common = set.intersection(*(set(v) for v in models.values()))
        if not common:
            continue
        rows = []
        for m, sc in sorted(models.items()):
            row = {"model": m, "n": len(common)}
            for k in METRICS:
                vals = [sc[i].get(k) for i in common if sc[i].get(k) is not None]
                row[k] = round(statistics.mean(vals), 4) if vals else None
            rows.append(row)
        rows.sort(key=lambda r: -(r["facts_f1"] or 0))
        out["tables"].append({"set": s, "task": task, "n_common": len(common), "models": rows})
        print(f"\n{s} / {task}: {len(common)} common examples")
        for r in rows:
            print(f"  {r['model']:24s} f1={r['facts_f1']}  json={r['json_valid']}  fmt={r['format_ok']}  "
                  f"unsafe={r['unsafe']}" + (f"  lunar={r['lunar_complete']}" if r['lunar_complete'] is not None else ""))
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(f"\nwrote {OUT.relative_to(R.ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
