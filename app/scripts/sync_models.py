"""Copy what the live path needs into the app: the five system prompts, the TU Wien building brief exactly as the
models saw it in training, and the Token Factory model ids. No key and no address of our own endpoints goes in:
the server route reads those from the environment. Run from anywhere: python3 scripts/sync_models.py"""
import json
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
ROOT = APP.parent
TASKS = ["FLASH_CALL", "RADIO_LISTEN", "RADIO_SPEAK", "MAYDAY_LUNAR", "RECONCILE"]

prompts = {t: (ROOT / "data" / "prompts" / f"{t}.txt").read_text().strip() for t in TASKS}

brief = None
for line in (ROOT / "data" / "out" / "test_unseen_RADIO_LISTEN.jsonl").open():
    ex = json.loads(line)
    if ex["meta"].get("building") == "tuwien":
        m = re.match(r"BUILDING\n(.*?)\n\nROSTER", ex["messages"][1]["content"], re.S)
        if m:
            brief = m.group(1)
            break
assert brief, "no TU Wien example found"

out = {
    "prompts": prompts,
    "brief": brief,
    "token_factory": {
        "base_url": "https://api.tokenfactory.nebius.com/v1",
        "lightning": "nvidia/Nemotron-3_5-Lightning",
        "super_vl": "nvidia/Nemotron-3.5-Super-VL",
    },
}
(APP / "data" / "models.json").write_text(json.dumps(out, indent=1) + "\n")
print("wrote data/models.json:", ", ".join(f"{t} {len(p)} chars" for t, p in prompts.items()))
