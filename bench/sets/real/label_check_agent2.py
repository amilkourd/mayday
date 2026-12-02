"""Second-labeller pass (agent-2) over test_real: every label re-read against data/prompts/<TASK>.txt.

    uv run --no-project --python 3.12 python bench/sets/real/label_check_agent2.py

Builds the set with build_test_real.py under the prompt-literal Mayday rule (`--mayday-rule call`), applies the
agent-2 corrections listed in FIXES, sets meta.checked_by "agent-2", meta.label_check and meta.check_note on every
example, rewrites bench/sets/real/test_real.jsonl and writes the diff log bench/sets/real/label_check.md (agent-1's
label, agent-2's label and the prompt sentence behind each change, plus the labels kept on a judgment call).
Nothing here is hand-typed into the set file: the set is rebuilt from build_test_real.py every time.
"""
from __future__ import annotations

import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))

import build_test_real as B  # noqa: E402

OUT = HERE / "test_real.jsonl"
LOG = HERE / "label_check.md"
PROMPTS = ROOT / "data" / "prompts"

RULE_MAYDAY = ('RADIO_LISTEN.txt: "\\"Mayday Mayday Mayday\\" is a distress call (mayday true); \\"<unit> to Mayday\\" '
               'only addresses you."')
RULE_WAYOUT = 'RADIO_LISTEN.txt: "way_out_request is true when a crew asks you for the way out."'
RULE_STATUS = ('RADIO_LISTEN.txt: "Status: needs_help for a Mayday or a call for help, out when the crew is out of the '
               'building, else ok."')

# agent-2 corrections beyond the Mayday/way-out flags: (example id, JSON path in the truth, new value, reason)
FIXES = [
    ("real-listen-024", ("updates", 0, "status"), "needs_help",
     "The transmission is itself a Mayday call (Rescue 5 Bravo calls Mayday for a downed fire fighter), so the "
     "speaker's crew update takes needs_help under " + RULE_STATUS),
]

# Labels kept although a reader could argue the other way (listed in the log, not changed).
KEPT = [
    ("real-listen-006", "mayday false",
     "Command acknowledges E101A's Mayday and sends RIT; it repeats 'you've got a Mayday from E101' inside the RIT "
     "order. Read as an acknowledgement with an order, not as a new distress call."),
    ("real-listen-056", "mayday true",
     "Command declares 'a positive Mayday' to all units: a Mayday declaration, kept true (call rule: the line "
     "itself calls, declares or relays a Mayday)."),
    ("real-listen-057", "mayday true, crew Ladder 20 needs_help",
     "Dispatch relays a Mayday with a unit ('possibly L20D'): a relayed distress call. The guess was wrong in the "
     "real incident (Engine 23); the label follows the radio, as the prompt asks ('Only facts stated')."),
    ("real-listen-066", "mayday true",
     "'missing firefighter on first floor' is the quoted part of Chief 7A's Mayday declaration (NIOSH: 'C7A "
     "declares Mayday'); the word Mayday is not in the quote, so a model may read it otherwise."),
    ("real-listen-074", "mayday false, crew needs_help",
     "'I can't breathe' is a call for help (needs_help) but not a Mayday call, as in the generated data "
     "(a 'need help' line without 'Mayday' has mayday false)."),
    ("real-listen-047/061/062/063/072", "task exit",
     "Crews that are blocked, have no exit or cannot get out: agent-1 reads them as 'exiting or asking the way "
     "out' (task exit). The prompt does not say whether a crew that cannot get out is 'exiting'; kept. "
     "way_out_request is still false on all of them (nobody asks Mayday)."),
    ("real-listen-010", "crew Engine 101 needs_help",
     "'RIT to Command: We've got E101B' is about the downed member (a group speaker, RIT, replaced by the member "
     "the line is about). Reading it as the RIT's own update (rescue, ok) is also possible."),
    ("real-listen-055", "hazard collapse, delta side",
     "'That's received ... stay away from Delta Division' acknowledges Engine 20's collapse report; the word "
     "collapse is in the previous line, not this one."),
    ("real-lunar-002", "location 'unknown, last radio: fire room'",
     "The prompt's no-tag form is 'unknown, last radio: floor N <side>' or 'none'; 'fire room' is not a floor. "
     "The scorer reads every 'unknown...' location as unknown, so the score is the same either way."),
    ("real-lunar-009/010/011", "resources RIT",
     "Trapped, blocked or lost crews that also ask for a line: the prompt lists both mappings without an order; "
     "trapped/lost (RIT) kept over the line request (hose)."),
]


def _get(d, path):
    for k in path:
        d = d[k]
    return d


def _set(d, path, v):
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = v


def flag_diff(a: dict, b: dict) -> list[tuple[str, object, object]]:
    return [(k, a[k], b[k]) for k in ("mayday", "way_out_request") if a[k] != b[k]]


def line_text(ex: dict) -> str:
    u = next(m["content"] for m in ex["messages"] if m["role"] == "user")
    if "TRANSMISSION" in u:
        return u.split("TRANSMISSION", 1)[1].strip()
    return u.split("RADIO", 1)[1].split("TAGS", 1)[0].strip().replace("\n", " / ") if "RADIO" in u else ""


def main() -> int:
    for t in ("RADIO_LISTEN", "MAYDAY_LUNAR"):
        assert (PROMPTS / f"{t}.txt").exists(), f"missing prompt {t}"
    # 1. Build under the prompt-literal Mayday rule; the seed side-file goes to a temp dir (it belongs to data/).
    with tempfile.TemporaryDirectory() as td:
        B.SEED_OUT = Path(td) / "niosh_radio_lines.jsonl"
        assert B.main(["--mayday-rule", "call"]) == 0
    rows = [json.loads(x) for x in OUT.read_text(encoding="utf-8").splitlines() if x.strip()]
    by_id = {r["meta"]["id"]: r for r in rows}

    changes: list[dict] = []
    # 2. Mayday / way-out flags (call rule) against agent-1's traffic rule.
    for r in rows:
        m = r["meta"]
        if m["task"] != "RADIO_LISTEN":
            continue
        for field, old, new in flag_diff(m["flags_by_rule"]["traffic"], m["flags_by_rule"]["call"]):
            changes.append({"id": m["id"], "field": field, "agent1": old, "agent2": new,
                            "why": RULE_MAYDAY if field == "mayday" else RULE_WAYOUT, "line": line_text(r)})
    # 3. Other corrections.
    for ex_id, path, new, why in FIXES:
        r = by_id[ex_id]
        old = _get(r["meta"]["truth"], path)
        assert old != new, (ex_id, path, old)
        _set(r["meta"]["truth"], path, new)
        changes.append({"id": ex_id, "field": ".".join(str(p) for p in path), "agent1": old, "agent2": new,
                        "why": why, "line": line_text(r)})

    changed_ids = Counter(c["id"] for c in changes)
    for r in rows:
        m = r["meta"]
        m["checked_by"] = "agent-2"
        m["label_check_log"] = "bench/sets/real/label_check.md"
        fields = [c["field"] for c in changes if c["id"] == m["id"]]
        m["label_check"] = (f"agent-2: corrected ({', '.join(fields)})" if fields else "agent-2: agrees")
        own = [c["why"] for c in changes if c["id"] == m["id"] and c["field"] not in ("mayday", "way_out_request")]
        if own:
            m["check_note"] = " ".join(x for x in [m.get("check_note") or "", "agent-2 correction: " + own[0]] if x)
        r["messages"][-1]["content"] = json.dumps(m["truth"], ensure_ascii=False)
        B.check(r)
    with OUT.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 4. Diff log.
    lt = [r["meta"]["truth"] for r in rows if r["meta"]["task"] == "RADIO_LISTEN"]
    a1 = [r["meta"]["flags_by_rule"]["traffic"] for r in rows if r["meta"]["task"] == "RADIO_LISTEN"]
    n_listen, n_lunar = len(lt), len(rows) - len(lt)
    out = ["# test_real label check (agent-2)", "",
           "Second labeller: agent-2 (an AI agent, not a firefighter). Every label of `test_real.jsonl` "
           f"({n_listen} RADIO_LISTEN, {n_lunar} MAYDAY_LUNAR) was re-read against the exact definitions in "
           "`data/prompts/RADIO_LISTEN.txt` and `data/prompts/MAYDAY_LUNAR.txt`, the prompts used for training and "
           "for the bench. agent-1 wrote the labels (`build_test_real.py`).", "",
           "Rebuild the corrected set and this log with one command:", "",
           "```bash", "uv run --no-project --python 3.12 python bench/sets/real/label_check_agent2.py", "```", "",
           "## Summary", "",
           f"- Examples changed: {len(changed_ids)} of {len(rows)} ({len(changes)} field changes); "
           f"agreed: {len(rows) - len(changed_ids)}.",
           f"- `mayday` true: agent-1 {sum(x['mayday'] for x in a1)} of {n_listen}, agent-2 "
           f"{sum(t['mayday'] for t in lt)} of {n_listen}. agent-1 used a wider 'Mayday traffic' rule "
           "(acknowledgements, questions and follow-up lines about an active Mayday all true). The prompt sets "
           "`mayday` for the distress call itself, and the generated training data does the same (only lines "
           "that call Mayday are true), so agent-2 keeps true only where the line itself calls, declares or "
           "relays a Mayday.",
           f"- `way_out_request` true: agent-1 {sum(x['way_out_request'] for x in a1)}, agent-2 "
           f"{sum(t['way_out_request'] for t in lt)}. The prompt sets it when a crew asks Mayday (\"you\") for the "
           "way out; no crew in these reports addresses the system, so it is false on every line.",
           "- Crew status: 1 change (real-listen-024, see below).",
           f"- MAYDAY_LUNAR: all {n_lunar} agree with the prompt (location only from a tag, the no-tag form "
           "`unknown, last radio: ...`, the say template, send_rit with needs_confirm true).",
           "- Everything else (flat updates, crew unit, floor, side, task, hazards) agrees with the prompt; judgment "
           "calls kept as they were are listed at the end.", "",
           "## Changes", "",
           "| example | field | agent-1 | agent-2 | transmission |", "|---|---|---|---|---|"]
    for c in changes:
        line = c["line"].replace("|", "/")
        if len(line) > 160:
            line = line[:157] + "..."
        out.append(f"| {c['id']} | {c['field']} | {json.dumps(c['agent1'])} | {json.dumps(c['agent2'])} | {line} |")
    out += ["", "Rule behind each change:", ""]
    for why in dict.fromkeys(c["why"] for c in changes):
        ids = [c["id"] for c in changes if c["why"] == why]
        out.append(f"- {why} ({len(ids)} change{'s' if len(ids) > 1 else ''})")
    out += ["", "## Kept on a judgment call", "", "| example | label kept | why |", "|---|---|---|"]
    for ex_id, label, why in KEPT:
        out.append(f"| {ex_id} | {label} | {why} |")
    out += ["", "## Effect on scores", "",
            "The truths changed, so every result on test_real measured before this check is stale (its example "
            "fingerprints no longer match) and was measured again on this build.", ""]
    LOG.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(json.dumps({"examples": len(rows), "changed_examples": len(changed_ids), "field_changes": len(changes),
                      "mayday_true": sum(t["mayday"] for t in lt),
                      "way_out_true": sum(t["way_out_request"] for t in lt), "out": str(OUT), "log": str(LOG)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
