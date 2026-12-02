"""Build test_noisy: the spoken lines of a test_unseen sample go through the audio round trip of serve/audio.py
(Kokoro TTS voice -> siren / breathing-apparatus / PASS-alarm noise at 3 SNRs -> NVIDIA Parakeet on Modal),
and the transcript replaces the input text. Truths are unchanged.

    uv run --project bench --with modal python bench/make_noisy.py                       # test_unseen, 3 SNRs
    uv run --project bench --with modal python bench/make_noisy.py --source smoke --n 5  # quick check
    uv run --project bench python bench/make_noisy.py --simulate                          # text-only fallback

Writes bench/sets/noisy/test_noisy.jsonl and test_noisy_meta.json (mean WER per SNR). With --simulate it writes
test_noisy_sim.jsonl instead (seeded word drops, numbers as words, disfluencies; not audio, labelled as such).
Spoken lines: RADIO_LISTEN the TRANSMISSION section, FLASH_CALL every 'Resident:' turn, MAYDAY_LUNAR the RADIO
section, RECONCILE the quoted RADIO lines of its events.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from run import load_set, sample  # noqa: E402

OUT_DIR = HERE / "sets" / "noisy"
SPOKEN_TASKS = ("RADIO_LISTEN", "FLASH_CALL", "MAYDAY_LUNAR", "RECONCILE")
_HEADER_LINE = re.compile(r"^[A-Z][A-Z /()0-9,\-]*$")
_STAMP = re.compile(r"^\s*\[[\d:]+\]\s*")
_QUOTED_RADIO = re.compile(r'^\s*\[[\d:]+\]\s*RADIO\b[^:"]*:\s*"(?P<text>.+)"\s*$', re.M)


def _section(user: str, name: str) -> list[tuple[int, int, str]]:
    """Non-empty lines under an upper-case section header (data/ format: 'TRANSMISSION', 'RADIO')."""
    spans, pos, inside = [], 0, False
    for line in user.splitlines(keepends=True):
        bare = line.strip()
        if _HEADER_LINE.match(bare) and bare:
            inside = bare.split(" (")[0] == name
        elif inside and bare:
            st = _STAMP.match(line)
            a = pos + (st.end() if st else len(line) - len(line.lstrip()))
            b = pos + len(line.rstrip("\r\n").rstrip())
            if b > a:
                spans.append((a, b, user[a:b]))
        pos += len(line)
    return spans

_TX = re.compile(r'^(?P<pre>\s*(?:Transmission|Radio|Heard)\s*:\s*)(?P<q>"?)(?P<text>.+?)(?P=q)\s*$', re.M | re.I)
_RES = re.compile(r'^(?P<pre>\s*Resident\s*:\s*)(?P<text>.+?)\s*$', re.M | re.I)
_TXS = re.compile(r'^(?P<pre>\s*Transmissions\s*:\s*)(?P<text>\[.*\])\s*$', re.M | re.I)


def spoken_spans(task: str, user: str) -> list[tuple[int, int, str]]:
    """(start, end, text) of each spoken line in the user message that the round trip replaces."""
    if task == "RADIO_LISTEN":
        sec = _section(user, "TRANSMISSION")
        if sec:
            return sec
        m = None
        for m in _TX.finditer(user):
            pass
        return [(m.start("text"), m.end("text"), m.group("text"))] if m else []
    if task == "RECONCILE":
        return [(m.start("text"), m.end("text"), m.group("text")) for m in _QUOTED_RADIO.finditer(user)]
    if task == "FLASH_CALL":  # every resident turn was heard over the phone
        return [(m.start("text"), m.end("text"), m.group("text")) for m in _RES.finditer(user)]
    if task == "MAYDAY_LUNAR":
        sec = _section(user, "RADIO")
        if sec:
            return sec
        m = _TXS.search(user)
        if not m:
            return []
        try:
            lst = json.loads(m.group("text"))
        except ValueError:
            return []
        spans, base = [], m.start("text")
        for t in lst if isinstance(lst, list) else []:
            if not isinstance(t, str):
                continue
            enc = json.dumps(t, ensure_ascii=False)[1:-1]
            k = user.find(enc, base)
            if k >= 0:
                spans.append((k, k + len(enc), t))
                base = k + len(enc)
        return spans
    return []


def replace_spans(user: str, spans: list[tuple[int, int, str]], new: list[str], json_escape: bool) -> str:
    out, last = [], 0
    for (a, b, _), t in zip(spans, new):
        out.append(user[last:a])
        out.append(json.dumps(t, ensure_ascii=False)[1:-1] if json_escape else t.replace('"', "'"))
        last = b
    out.append(user[last:])
    return "".join(out)


# ---------------------------------------------------------------------------------------------------------------
# Text-level simulation (fallback, clearly labelled)
# ---------------------------------------------------------------------------------------------------------------
_DIG = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven",
        "8": "eight", "9": "nine"}


def simulate(text: str, level: float, rng: random.Random) -> str:
    words = text.split()
    out = []
    for w in words:
        r = rng.random()
        if r < 0.08 * level:
            continue                                     # dropped word
        if re.fullmatch(r"\d\.\d[,.]?", w) and rng.random() < 0.5:
            w = f"{_DIG[w[0]]} {_DIG[w[2]]}" + w[3:]      # 2.2 -> two two
        elif re.fullmatch(r"\d[,.]?", w) and rng.random() < 0.5:
            w = _DIG[w[0]] + w[1:]
        if rng.random() < 0.06 * level:
            out.append(rng.choice(["uh", "um", "uh,"]))
        out.append(w)
    if out and rng.random() < 0.3 * level:
        out = out[1:]                                    # clipped start (push-to-talk)
    return re.sub(r"[,.]", "", " ".join(out)).lower() if level > 1 else " ".join(out)


# ---------------------------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Build the noisy test set from a test_unseen sample")
    ap.add_argument("--source", default="test_unseen", help="set to sample from (run.py set name or glob)")
    ap.add_argument("--n", type=int, default=40, help="examples per spoken task")
    ap.add_argument("--snrs", default="10,0,-5", help="three SNRs in dB")
    ap.add_argument("--noise", default="cycle", help="mix | siren | scba | pass | cycle (see serve/audio.py)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--radio", action="store_true", help="also apply the radio channel filter of serve/audio.py")
    ap.add_argument("--simulate", action="store_true", help="text-level noise instead of audio (labelled sim)")
    ap.add_argument("--chunk", type=int, default=48)
    ap.add_argument("--name", default=None, help="output set name (default test_noisy, or test_noisy_sim)")
    a = ap.parse_args()

    exs, files = load_set(a.source)
    exs = [e for e in exs if e["meta"]["task"] in SPOKEN_TASKS]
    picked = sample(exs, a.n, a.seed)
    items = []  # (example, spans)
    for e in picked:
        user_idx = max(i for i, m in enumerate(e["_prompt"]) if m.get("role") == "user")
        spans = spoken_spans(e["meta"]["task"], e["_prompt"][user_idx]["content"])
        if spans:
            items.append((e, user_idx, spans))
    if not items:
        print(f"no spoken lines found in {a.source} ({len(exs)} spoken-task examples, files {files})")
        return 1
    texts = [s[2] for _, _, spans in items for s in spans]
    snrs = [float(x) for x in a.snrs.split(",")]
    print(f"{len(items)} examples, {len(texts)} spoken lines from {a.source}; SNRs {snrs}; noise {a.noise}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows_by_snr: dict[float, list[dict]] = {}
    if a.simulate:
        for k, snr in enumerate(snrs):
            rng = random.Random(a.seed * 1000 + k)
            level = {0: 0.5, 1: 1.0, 2: 2.0}.get(k, 1.0)
            rows_by_snr[snr] = [{"text": t, "transcript": simulate(t, level, rng), "noise": "text-sim",
                                 "snr_db": snr, "voice": None, "wer": None} for t in texts]
        set_name = a.name or "test_noisy_sim"
    else:
        try:
            import modal
        except ImportError:
            print("modal is not installed: run with `uv run --project bench --with modal ...`")
            return 1
        Audio = modal.Cls.from_name("mayday-audio", "Audio")
        audio = Audio()
        for snr in snrs:
            t0 = time.time()
            got: list[dict] = []
            for i in range(0, len(texts), a.chunk):
                got += audio.roundtrip_detail.remote(texts[i:i + a.chunk], snr_db=snr, noise=a.noise,
                                                     seed=a.seed, radio=a.radio)
            rows_by_snr[snr] = got
            w = [r.get("wer") for r in got if r.get("wer") is not None]
            print(f"SNR {snr:+.0f} dB: {len(got)} lines, mean WER {sum(w) / len(w) if w else float('nan'):.3f} "
                  f"({time.time() - t0:.0f}s)")
        set_name = a.name or "test_noisy"

    out_path = OUT_DIR / f"{set_name}.jsonl"
    n_out = 0
    wer_by = defaultdict(list)
    with open(out_path, "w") as fh:
        for snr, rows in rows_by_snr.items():
            k = 0
            for e, user_idx, spans in items:
                parts = rows[k:k + len(spans)]
                k += len(spans)
                new_t = [p.get("transcript") or "" for p in parts]
                msgs = [dict(m) for m in e["messages"]]
                # messages[user_idx] is the same index in the full list: _prompt is a prefix of messages
                user = msgs[user_idx]["content"]
                in_json_list = e["meta"]["task"] == "MAYDAY_LUNAR" and not _section(user, "RADIO")
                msgs[user_idx]["content"] = replace_spans(user, spans, new_t, in_json_list)
                meta = {k2: v for k2, v in e["meta"].items()}
                meta.update({"id": f"{e['_id']}@{snr:+.0f}dB", "split": set_name, "source_id": e["_id"],
                             "source_set": a.source,
                             "noise": {"snr_db": snr, "kinds": [p.get("noise") for p in parts],
                                       "voices": [p.get("voice") for p in parts],
                                       "wer": [p.get("wer") for p in parts], "asr": parts[0].get("asr") if parts else None,
                                       "original": [s[2] for s in spans], "transcript": new_t,
                                       "radio_filter": a.radio}})
                for p in parts:
                    if p.get("wer") is not None:
                        wer_by[snr].append(p["wer"])
                fh.write(json.dumps({"messages": msgs, "meta": meta}, ensure_ascii=False) + "\n")
                n_out += 1
    summary = {"set": set_name, "source": a.source, "source_files": [str(Path(f).name) for f in files],
               "examples": n_out, "lines_per_snr": len(texts), "snrs_db": snrs, "noise": a.noise,
               "simulated": a.simulate, "radio_filter": a.radio,
               "mean_wer": {f"{s:+.0f}": (round(sum(v) / len(v), 4) if v else None) for s, v in wer_by.items()},
               "pipeline": "text-level simulation" if a.simulate else
               "Kokoro-82M TTS -> synthetic siren/SCBA/PASS noise -> NVIDIA Parakeet ASR (serve/audio.py on Modal)",
               "command": "uv run --project bench " + ("" if a.simulate else "--with modal ") +
                          "python bench/make_noisy.py " + " ".join(sys.argv[1:])}
    (OUT_DIR / f"{set_name}_meta.json").write_text(json.dumps(summary, indent=1))
    print(f"wrote {out_path.relative_to(HERE.parent)}: {n_out} examples; mean WER {summary['mean_wer']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
