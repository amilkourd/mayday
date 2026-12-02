"""Scaling-curve points from train/eval_quick.py reports -> bench/results/scaling.json (report.py draws them).

    uv run --project bench --with modal python bench/scaling_from_evals.py --runs scale-1k,scale-3k,scale-10k,flash-lora-v1

For each run: the number of training examples is read from mayday-ckpt:/<run>/summary.json (data.kept, summed over
the tasks), the scores from mayday-ckpt:/evals/<tag>.json, written by
`modal run train/eval_quick.py ... --tag <tag>` (tag = the run name, or give it as run=tag). facts_f1 and unsafe are
means over every scored example of the tasks in that report. Every run must be evaluated with the same --n and
--tasks, so the points are comparable. Nothing is typed by hand.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "results" / "scaling.json"


def read_json(vol, path: str) -> dict:
    return json.loads(b"".join(vol.read_file(path)))


def main() -> int:
    ap = argparse.ArgumentParser(description="eval_quick reports -> results/scaling.json")
    ap.add_argument("--runs", required=True, help="comma-separated run names in mayday-ckpt (run or run=eval_tag)")
    ap.add_argument("--family", default="Seraph Flash")
    ap.add_argument("--volume", default="mayday-ckpt")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()

    import modal

    vol = modal.Volume.from_name(a.volume)
    points, task_sets = [], set()
    for item in [x.strip() for x in a.runs.split(",") if x.strip()]:
        run, _, tag = item.partition("=")
        tag = tag or run
        summary = read_json(vol, f"{run}/summary.json")
        kept = (summary.get("data") or {}).get("kept") or {}
        n_train = int(sum(kept.values()))
        rep = read_json(vol, f"evals/{tag}.json")
        tasks = rep.get("per_task") or {}
        n_eval = sum(int(t.get("n", 0)) for t in tasks.values())
        if not n_train or not n_eval:
            raise SystemExit(f"{run}: train examples {n_train}, scored examples {n_eval}: nothing to plot")
        mean = lambda k: round(sum(t[k] * t["n"] for t in tasks.values()) / n_eval, 4)  # noqa: E731
        task_sets.add(tuple(sorted(tasks)))
        points.append({"model": run, "label": f"{a.family}, {n_train:,} examples", "family": a.family,
                       "train_examples": n_train, "facts_f1": mean("facts_f1"), "unsafe": mean("unsafe"),
                       "json_valid": mean("json_valid"), "n_eval": n_eval, "tasks": sorted(tasks),
                       "train_tasks": sorted(kept), "eval_report": f"{a.volume}:/evals/{tag}.json"})
        print(f"{run:24s} train={n_train:6d} eval n={n_eval:4d} facts_f1={points[-1]['facts_f1']} "
              f"unsafe={points[-1]['unsafe']}")
    if len(task_sets) > 1:
        raise SystemExit(f"eval reports cover different tasks {sorted(task_sets)}: rerun eval_quick with the same --tasks")
    out = {"made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "method": "train/eval_quick.py on test_unseen (greedy, same --n and --tasks for every run); "
                     "train examples from each run's summary.json",
           "command": "uv run --project bench --with modal python bench/scaling_from_evals.py --runs " + a.runs,
           "points": sorted(points, key=lambda p: p["train_examples"])}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"wrote {a.out} ({len(points)} points); now run: uv run --project bench python bench/report.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
