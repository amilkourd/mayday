"""How many model calls one incident makes, per task: the profile behind "cost per incident".

Regenerates the 160 test_unseen incidents with the data part's own generator (data/generator.py and data/build.py,
imported read-only, same seeds as build.py) and counts every candidate call of each task in a full incident:
each resident turn (FLASH_CALL), each transmission heard (RADIO_LISTEN), each event spoken (RADIO_SPEAK), each
Mayday (MAYDAY_LUNAR), each reconcile pass (RECONCILE). Writes bench/results/incident_profile.json.

    uv run --project bench python bench/incident_profile.py
"""
from __future__ import annotations

import json
import random
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OUT = HERE / "results" / "incident_profile.json"


def main() -> int:
    sys.path.insert(0, str(DATA))
    try:
        import build as B  # noqa: E402  (data part, read-only)
        import generator as G  # noqa: E402
    except Exception as ex:  # noqa: BLE001
        print(f"cannot import the data generator: {type(ex).__name__}: {ex}")
        return 1
    n = 160
    rng = random.Random("test_unseen-incidents")  # same stream as data/build.py make_test_unseen
    tuw = G.load_tuwien()
    counts: dict[str, list[int]] = {}
    for i in range(n):
        bld = B.heldout_building(i, tuw, 0.4, rng)
        inc = G.gen_incident(bld, seed=10_000 + i, split="test_unseen")
        for t, lst in B.candidates(inc).items():
            counts.setdefault(t, []).append(len(lst))
    prof = {t: round(statistics.fmean(v), 3) for t, v in counts.items()}
    res = {"calls_per_incident": prof, "total_calls_per_incident": round(sum(prof.values()), 2),
           "n_incidents": n, "spread": {t: [min(v), max(v)] for t, v in counts.items()},
           "source": "data/generator.py gen_incident + data/build.py candidates, test_unseen seeds 10000-10159",
           "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "command": "uv run --project bench python bench/incident_profile.py"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res["calls_per_incident"]), "total", res["total_calls_per_incident"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
