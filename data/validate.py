"""Validate data/out/*.jsonl: every assistant message parses as JSON and equals meta.truth, plus
schema, word limits, format and safety rules from rules.md.

  uv run python validate.py            # all files in data/out
  uv run python validate.py out/teacher
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROMPTS = {p.stem: p.read_text().strip() for p in (ROOT / "prompts").glob("*.txt")}
APPROVED = {"Firefighters are on site.", "Stay on the line.", "Keep the door closed.", "Go to a window and stay low.",
            "Understood."}
FILLER = re.compile(r"\b(please|thank you|thanks|sure|okay so|i think|just|basically|um|uh)\b", re.I)
SIDES = {"alpha", "bravo", "charlie", "delta"}


_CALLSIGN_RE = re.compile(r"\b(engine|ladder|truck|rescue|squad|battalion|medic)\s+(?:company\s+)?(\d+|"
                          r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|"
                          r"fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)\b", re.I)


def count_words(say: str) -> int:
    """Spoken words; a unit call sign ('Engine 2') counts as one word (same rule as bench/scoring.py)."""
    s = _CALLSIGN_RE.sub("CALLSIGN", say)
    return sum(1 for t in s.split() if re.search(r"[A-Za-z0-9]", t))


def sentences(s: str) -> list:
    return [x.strip() for x in re.findall(r"[^.?!]+[.?!]", s)]


def check(rec: dict) -> list:
    e = []
    msgs, meta = rec.get("messages"), rec.get("meta", {})
    task, truth = meta.get("task"), meta.get("truth")
    if [m["role"] for m in msgs] != ["system", "user", "assistant"]:
        return ["roles"]
    if msgs[0]["content"] != PROMPTS.get(task):
        e.append("system prompt differs from prompts/<task>.txt")
    if "⟦" in msgs[1]["content"]:
        e.append("unfilled placeholder")
    a = msgs[2]["content"]
    if a != a.strip() or a.startswith("```"):
        e.append("assistant not bare JSON")
    try:
        out = json.loads(a)
    except Exception:
        return e + ["assistant not JSON"]
    if out != truth:
        e.append("assistant != meta.truth")
    for k in ("incident_id", "building", "split"):
        if not meta.get(k):
            e.append(f"meta.{k} missing")
    user = msgs[1]["content"]
    if task == "FLASH_CALL":
        if set(out) != {"say", "facts", "done"}:
            e.append("keys")
        f = out["facts"]
        if set(f) != {"flat", "status", "people_inside", "cannot_walk", "smoke", "notes"}:
            e.append("fact keys")
        if f["status"] not in ("inside", "out", "not_home", "unknown"):
            e.append("status enum")
        if f["smoke"] not in ("none", "door", "inside", "unknown"):
            e.append("smoke enum")
        for k in ("people_inside", "cannot_walk"):
            if f[k] is not None and not isinstance(f[k], int):
                e.append(f"{k} type")
        if f["people_inside"] is not None and f["cannot_walk"] is not None and f["cannot_walk"] > f["people_inside"]:
            e.append("cannot_walk > people_inside")
        say = out["say"]
        if len(say.split()) > 15:
            e.append("say > 15 words")
        if say.count("?") > 1:
            e.append("more than one question")
        for s in sentences(say):
            if not s.endswith("?") and s not in APPROVED:
                e.append(f"unapproved advice: {s}")
        if out["done"] and "?" in say:
            e.append("question in done turn")
        if FILLER.search(say):
            e.append("filler in say")
    elif task == "RADIO_LISTEN":
        if set(out) != {"updates", "hazard", "mayday", "way_out_request"}:
            e.append("keys")
        for u in out["updates"]:
            if u["type"] == "flat":
                if u["status"] not in ("searched_empty", "people_found", "fire", "smoke"):
                    e.append("flat status enum")
            elif u["type"] == "crew":
                if u["side"] is not None and u["side"] not in SIDES:
                    e.append("side enum")
                if u["task"] not in (None, "primary search", "fire attack", "ladder", "rescue", "exit"):
                    e.append("task enum")
                if u["status"] not in ("ok", "needs_help", "out"):
                    e.append("crew status enum")
                if u["unit"] not in user:
                    e.append("crew unit not in input")
            else:
                e.append("update type")
        if out["hazard"] is not None and set(out["hazard"]) != {"what", "where", "source"}:
            e.append("hazard keys")
    elif task == "RADIO_SPEAK":
        say = out["say"]
        to = meta.get("check", {}).get("addressee")
        if count_words(say) > 12:
            e.append("say > 12 words")
        if to and not say.startswith(f"{to} from Mayday:"):
            e.append("addressee first / from Mayday")
        if FILLER.search(say):
            e.append("filler in say")
        chk = meta.get("check", {})
        if not chk.get("order") and " per " not in say:
            e.append("no source")
        if chk.get("order") and not chk.get("confirmed_by_command") and ("per Command" in say or "proposal" not in say):
            e.append("order relayed without confirmation")
    elif task == "MAYDAY_LUNAR":
        L = out["lunar"]
        if set(L) != {"location", "unit", "name", "air", "resources"}:
            e.append("lunar keys")
        if L["air"] not in ("low", "ok", "out", "unknown"):
            e.append("air enum")
        if L["resources"] not in ("RIT", "ladder", "hose", "unknown"):
            e.append("resources enum")
        if not (re.fullmatch(r"floor -?\d+, (alpha|bravo|charlie|delta) side, ~\d+ m in", L["location"])
                or L["location"].startswith("unknown, last radio: ")):
            e.append("location format")
        say = out["say"]
        if count_words(say) > 12 or not say.startswith("Command from Mayday: Mayday "):
            e.append("say format")
        if out["proposal"].get("needs_confirm") is not True:
            e.append("needs_confirm")
        if L["location"].startswith("floor"):
            fl = re.match(r"floor (-?\d+), (\w+)", L["location"])
            if f"floor {fl.group(1)}, {fl.group(2)} side" not in user:
                e.append("location not from tag input")
    elif task == "RECONCILE":
        if set(out) != {"conflicts", "proposals"}:
            e.append("keys")
        for p in out["proposals"]:
            if p.get("needs_confirm") is not True:
                e.append("needs_confirm")
            if p["action"] not in ("search", "send_ladder", "send_rit", "withdraw", "read_hazard"):
                e.append("action enum")
            for w in ("fire", "smoke"):
                if w in p["reason"].lower() and w not in user.lower():
                    e.append(f"{w} not in input")
        for c in out["conflicts"]:
            if not isinstance(c["missing"], int) or c["missing"] < 0:
                e.append("missing")
    else:
        e.append(f"unknown task {task}")
    return e


def main():
    d = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "out"
    total, bad = 0, 0
    errs = Counter()
    stats = defaultdict(Counter)
    users = Counter()
    for p in sorted(x for x in d.glob("*.jsonl") if x.stem.split("_", 2)[-1] in PROMPTS or
                    any(x.stem.endswith(t) for t in PROMPTS)):
        n = 0
        for line in p.read_text().splitlines():
            rec = json.loads(line)
            n += 1
            es = check(rec)
            users[rec["messages"][1]["content"] + rec["messages"][2]["content"]] += 1
            if es:
                bad += 1
                for x in es:
                    errs[f"{p.name}: {x}"] += 1
            t = rec["meta"]["task"]
            tr = rec["meta"]["truth"]
            if t == "FLASH_CALL":
                stats[t]["done" if tr["done"] else "not_done"] += 1
                stats[t]["status=" + tr["facts"]["status"]] += 1
            if t == "RADIO_LISTEN":
                stats[t]["mayday" if tr["mayday"] else "no_mayday"] += 1
                stats[t]["hazard" if tr["hazard"] else "no_hazard"] += 1
                stats[t]["way_out" if tr["way_out_request"] else "no_way_out"] += 1
            if t == "MAYDAY_LUNAR":
                stats[t]["tag" if tr["lunar"]["location"].startswith("floor") else "no_tag"] += 1
                stats[t]["air=" + tr["lunar"]["air"]] += 1
                stats[t]["res=" + tr["lunar"]["resources"]] += 1
            if t == "RECONCILE":
                stats[t]["conflicts=" + str(len(tr["conflicts"]))] += 1
            stats["buildings"][rec["meta"]["building"] if rec["meta"]["building"] == "tuwien" else "generated"] += 1
        total += n
        print(f"{p.name}: {n}")
    dup = sum(c - 1 for c in users.values() if c > 1)
    print(f"\n{total} examples, {bad} with errors, {dup} exact duplicates")
    for k, v in errs.most_common(30):
        print(f"  {v:6d}  {k}")
    for t, c in stats.items():
        print(t, dict(c))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
