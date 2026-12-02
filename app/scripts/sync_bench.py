"""Copies the bench's real results into data/bench.json, the file the /bench page reads.
Run before each deploy:  python3 scripts/sync_bench.py
Nothing is invented here: a model or set that has no run stays empty on the page.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "bench" / "results"
dst = ROOT / "app" / "data" / "bench.json"
cur = json.loads(dst.read_text(encoding="utf-8")) if dst.exists() else {}

results = json.loads((RES / "results.json").read_text(encoding="utf-8"))
site = json.loads((RES / "site.json").read_text(encoding="utf-8")) if (RES / "site.json").exists() else {}

out = dict(results)
out["hardware"] = site.get("hardware") or cur.get("hardware") or []
scaling = (site.get("charts") or {}).get("scaling")
out["scaling"] = scaling if isinstance(scaling, dict) and scaling.get("points") else cur.get("scaling")


def scrub(x):
    """Drops the raw run commands and names the hosting neutrally: internal tooling is not a result."""
    if isinstance(x, dict):
        return {k: scrub(v) for k, v in x.items() if k != "command"}
    if isinstance(x, list):
        return [scrub(v) for v in x]
    if isinstance(x, str):
        return re.sub(r"(?i)\bmodal\b", "self-hosted", x).replace("self-hosted vLLM on self-hosted", "self-hosted vLLM")
    return x


out = scrub(out)
SERAPH = ("seraph-flash", "seraph-120b")
done = all(any(k.split("|")[0].startswith(m) for k in results.get("runs", {})) for m in SERAPH)
out["status"] = "done" if done else "running"
dst.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(dst, dst.stat().st_size, "bytes ·", len(results.get("runs", {})), "runs · status", out["status"],
      "· charts in site.json:", list((site.get("charts") or {}).keys()))
