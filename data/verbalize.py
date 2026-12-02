"""Verbalizers: what people say, from structured facts.

template : code only. Varied templates, spoken disfluencies and ASR-style noise (dropped words,
           homophones, numbers as words, clipped radio). Every truth-bearing span is "protected":
           noise may re-spell it (2.2 -> "two point two") but never drops or changes it.
teacher  : an OpenAI-compatible model rewrites the clean template utterance into realistic speech.
           check_drift() rejects any rewrite whose flat ids, counts, floors (ordinals too), units or names
           drift, or where a label cue (side, smoke, fire, pets, hazard, Mayday cause or air, search result,
           exit) appears or vanishes, or Mayday's question is echoed; the rejected utterance keeps its template text.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
       "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
       "nineteen", "twenty"]
ORD = {2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth",
       9: "ninth", 10: "tenth", 11: "eleventh", 12: "twelfth", 13: "thirteenth"}
ORD_NUM = {2: "2nd", 3: "3rd", 4: "4th", 5: "5th", 6: "6th", 7: "7th", 8: "8th", 9: "9th", 10: "10th",
           11: "11th", 12: "12th", 13: "13th"}
DIGIT_WORD = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six",
              "7": "seven", "8": "eight", "9": "nine"}


def nw(n: int) -> str:
    return NUM[n] if 0 <= n < len(NUM) else str(n)


def cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


# --------------------------------------------------------------------------------------------
# Utterance container
# --------------------------------------------------------------------------------------------
@dataclass
class Utt:
    clean: str                      # template text, digits for every fact
    facts: list                     # [(surface, kind)] protected spans; kind in flat|unit|floor|count|name|side|key
    kind: str                       # resident | radio
    ctx: str                        # one line for the teacher: who speaks, situation
    level: str = "light"            # noise level: clean|light|heavy
    seed: int = 0
    name_typos: bool = False        # allow ASR misspelling of surnames (label comes from the roster)

    def key(self) -> str:
        h = hashlib.sha1(f"{self.kind}|{self.ctx}|{self.clean}".encode()).hexdigest()
        return h[:20]


class B:
    """Tiny builder: t() adds plain words, f() adds a protected fact."""

    def __init__(self):
        self.parts: list[str] = []
        self.facts: list[tuple[str, str]] = []

    def t(self, s: str) -> "B":
        if s:
            self.parts.append(s)
        return self

    def f(self, s: str, kind: str) -> "B":
        if s:
            self.parts.append(s)
            self.facts.append((s, kind))
        return self

    def text(self) -> str:
        s = "".join(self.parts)
        s = re.sub(r"\s+", " ", s).strip()
        s = re.sub(r"\s+([,.!?])", r"\1", s)
        return s


def fill(tpl: str, slots: dict, rng: random.Random | None = None) -> tuple[str, list]:
    """Fill a template like 'We are in {F}, {SIDE} side'. slots: name -> (surface, kind|None)."""
    b = B()
    for piece in re.split(r"(\{[A-Z_0-9]+\})", tpl):
        m = re.fullmatch(r"\{([A-Z_0-9]+)\}", piece)
        if m:
            surface, kind = slots[m.group(1)]
            if kind:
                b.f(surface, kind)
            else:
                b.t(surface)
        else:
            b.t(piece)
    return b.text(), b.facts


# --------------------------------------------------------------------------------------------
# Spoken forms of facts (clean = digits)
# --------------------------------------------------------------------------------------------
def floor_phrase(n: int, ground: int, rng: random.Random, radio: bool) -> str:
    """Clean spoken phrase for a floor number in the building's own numbering."""
    if n < 0:
        return rng.choice(["Division B", "basement", "floor -1"] if radio else ["basement", "the basement", "floor -1"])
    if n == ground:
        if ground == 1 and radio:
            return rng.choice(["Division 1", "floor 1", "ground floor"])
        return rng.choice(["ground floor", "the ground floor"])
    opts = [f"floor {n}"]
    if radio:
        opts += [f"Division {n}", f"Division {n}"]
    if n in ORD:
        opts += [f"{ORD[n]} floor", f"{ORD_NUM[n]} floor"]
    return rng.choice(opts)


def flat_prefix(style: str, rng: random.Random, radio: bool) -> str:
    if style == "apartment":
        return rng.choice(["apartment ", "apartment ", "number ", "unit "])
    if radio:
        return rng.choice(["flat ", "flat ", "apartment ", "", ""])
    return rng.choice(["flat ", "", "apartment ", "number "])


def side_phrase(side: str, rng: random.Random) -> str:
    return rng.choice([f"{side} side", f"{side} side", f"side {side}", f"{cap(side)} side"])


# numbers-as-words for protected spans (applied by the noise, not by templates)
def flat_words(fid: str, rng: random.Random) -> str:
    if re.fullmatch(r"-?\d+\.\d+", fid):
        a, b = fid.split(".")
        return rng.choice([f"{_spell_int(a)} point {_spell_int(b)}", f"{_spell_int(a)} {_spell_int(b)}",
                           f"{_spell_int(a)} dot {_spell_int(b)}"])
    m = re.fullmatch(r"(\d+)([A-H])", fid)
    if m:
        letter = m.group(2)
        bee = {"A": "a", "B": "bee", "C": "see", "D": "dee", "E": "e", "F": "f", "G": "gee", "H": "h"}[letter]
        return rng.choice([f"{_spell_int(m.group(1))} {letter}", f"{_spell_int(m.group(1))} {bee}",
                           f"{m.group(1)} {letter}"])
    if re.fullmatch(r"\d{3,4}", fid):
        fl, pos = fid[:-2], fid[-2:]
        pos_w = DIGIT_WORD[pos[1]] if pos[0] == "0" else _spell_int(pos)
        return rng.choice([f"{_spell_int(fl)} oh {pos_w}", f"{_spell_int(fl)} zero {pos_w}",
                           f"{_spell_int(fl)} {pos_w}" if pos[0] != "0" else f"{_spell_int(fl)} oh {pos_w}"])
    if re.fullmatch(r"\d+", fid):
        return _spell_int(fid)
    return fid


def _spell_int(s: str) -> str:
    n = int(s)
    if 0 <= n <= 20:
        return NUM[n]
    if n < 100:
        tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"][n // 10]
        return tens + ("" if n % 10 == 0 else "-" + NUM[n % 10])
    return " ".join(DIGIT_WORD[c] for c in s)


def fact_words(surface: str, kind: str, rng: random.Random) -> str:
    """Re-spell one protected span the way ASR or a speaker would. Never changes its meaning."""
    if kind == "flat":
        return flat_words(surface, rng)
    if kind == "count":
        if surface.isdigit():
            return nw(int(surface))
        return surface
    if kind == "unit":
        m = re.fullmatch(r"([A-Za-z]+) (\d+)", surface)
        if m:
            w = nw(int(m.group(2)))
            if m.group(2) == "2" and rng.random() < 0.08:
                w = "to"
            elif m.group(2) == "4" and rng.random() < 0.08:
                w = "for"
            return f"{m.group(1)} {w}"
        return surface
    if kind == "floor":
        s = surface
        s = re.sub(r"-1\b", "minus one", s)
        s = re.sub(r"\b(\d+)(st|nd|rd|th) floor", lambda m: f"{ORD.get(int(m.group(1)), m.group(1))} floor", s)
        s = re.sub(r"\b(Division|floor|Floor) (\d+)\b", lambda m: f"{m.group(1)} {nw(int(m.group(2)))}", s)
        return s
    if kind == "depth":
        return re.sub(r"\d+", lambda m: nw(int(m.group(0))), surface)
    return surface


NAME_TYPOS = [(r"z$", "s"), (r"ez$", "es"), (r"ski$", "sky"), (r"ph", "f"), (r"c([aou])", r"k\1"),
              (r"ll", "l"), (r"tt", "t"), (r"y$", "ie"), (r"ck", "k"), (r"ei", "ie"), (r"ou", "u")]


def name_typo(name: str, rng: random.Random) -> str:
    opts = [(p, r) for p, r in NAME_TYPOS if re.search(p, name, flags=re.I)]
    if not opts:
        return name
    p, r = rng.choice(opts)
    return re.sub(p, r, name, count=1, flags=re.I)


# --------------------------------------------------------------------------------------------
# ASR-style noise with protected spans
# --------------------------------------------------------------------------------------------
LEVELS = {
    "clean": dict(drop=0.0, homo=0.0, disfl=0.0, numwords=0.0, clip=0.0, asr_case=0.0, typo=0.0, static=0.0),
    "light": dict(drop=0.06, homo=0.05, disfl=0.06, numwords=0.35, clip=0.08, asr_case=0.35, typo=0.0, static=0.05),
    "heavy": dict(drop=0.16, homo=0.12, disfl=0.14, numwords=0.65, clip=0.3, asr_case=0.75, typo=0.25, static=0.2),
}
DROPPABLE = {"the", "a", "an", "is", "are", "was", "and", "to", "of", "that", "it's", "there's", "we've",
             "got", "so", "yeah", "okay", "be", "just", "now", "here", "with", "for", "this", "on"}
HOMOPHONES = {"there": "their", "they're": "there", "we're": "were", "you're": "your", "here": "hear",
              "right": "write", "side": "sighed", "stair": "stare", "stairs": "stares", "through": "threw",
              "way": "weigh", "wait": "weight", "coming": "comin", "going": "goin", "want": "wanna",
              "be": "bee", "see": "sea", "in": "inn", "hall": "haul", "bringing": "bring in",
              "moving": "movin", "copy": "coffee", "lost": "loss"}
FILLERS_RES = ["uh", "um", "uh", "oh god", "please", "I- I", "wait"]
FILLERS_RADIO = ["uh", "uh", "um", "[static]", "..."]


def _spans(text: str, facts: list) -> list:
    taken = [False] * len(text)
    spans = []
    for surface, kind in sorted(facts, key=lambda f: -len(f[0])):
        if not surface:
            continue
        pat = re.compile(r"(?<![\w.])" + re.escape(surface) + r"(?!\w|\.\d)", re.I)
        for m in pat.finditer(text):
            if any(taken[m.start():m.end()]):
                continue
            for i in range(m.start(), m.end()):
                taken[i] = True
            spans.append((m.start(), m.end(), kind))
    spans.sort()
    return spans


def segments(text: str, facts: list) -> list:
    segs, pos = [], 0
    for a, b, kind in _spans(text, facts):
        if a > pos:
            segs.append((text[pos:a], None))
        segs.append((text[a:b], kind))
        pos = b
    if pos < len(text):
        segs.append((text[pos:], None))
    return segs


def _noise_plain(seg: str, rng: random.Random, P: dict, kind: str) -> str:
    toks = re.split(r"(\s+)", seg)
    out = []
    fillers = FILLERS_RADIO if kind == "radio" else FILLERS_RES
    for tok in toks:
        if not tok or tok.isspace():
            out.append(tok)
            continue
        core = tok.strip(",.!?;:").lower()
        if core in DROPPABLE and rng.random() < P["drop"]:
            continue
        if core in HOMOPHONES and rng.random() < P["homo"]:
            rep = HOMOPHONES[core]
            tok = tok.lower().replace(core, rep) if tok.islower() else tok.replace(tok.strip(",.!?;:"), rep)
        if core and rng.random() < P["disfl"]:
            if rng.random() < 0.4 and core.isalpha():
                tok = f"{tok.strip(',.!?;:')} {tok}"          # word repetition
            else:
                tok = f" {rng.choice(fillers)} {tok}"
        out.append(tok)
    return "".join(out)


def _asr_case(s: str) -> str:
    s = s.lower()
    s = re.sub(r"(?<!\d)\.|\.(?!\d)", "", s)       # drop sentence periods, keep 2.2
    s = re.sub(r"[,!?;:\"]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def realize(utt: Utt, text: str | None = None) -> str:
    """Final noisy text of an utterance (template text, or a teacher rewrite of it)."""
    text = utt.clean if text is None else text
    P = LEVELS[utt.level]
    if utt.level == "clean":
        return text
    rng = random.Random(f"noise|{utt.seed}|{text}")
    segs = segments(text, utt.facts)
    out = []
    for i, (seg, kind) in enumerate(segs):
        if kind is None:
            out.append(_noise_plain(seg, rng, P, utt.kind))
            continue
        s = seg
        if kind == "name" and utt.name_typos and rng.random() < P["typo"]:
            s = name_typo(s, rng)
        elif kind in ("flat", "count", "unit", "floor", "depth") and rng.random() < P["numwords"]:
            s = fact_words(s, kind, rng)
        out.append(s)
    # radio clipping: the first plain words are cut, or the first letters of the call sign
    if utt.kind == "radio" and rng.random() < P["clip"] and out:
        first = out[0]
        if segs[0][1] is None and len(first.split()) >= 2:
            words = first.split(" ")
            out[0] = "... " + " ".join(words[1:])
        elif segs[0][1] == "unit" and len(first) > 6:
            out[0] = "..." + first[rng.choice([1, 2]):]
    s = "".join(out)
    if utt.kind == "radio" and rng.random() < P["static"]:
        s = s + rng.choice([" [static]", " ... [static]", "--"])
    s = re.sub(r"\s+", " ", s).strip()
    if rng.random() < P["asr_case"]:
        s = _asr_case(s)
    return s


# --------------------------------------------------------------------------------------------
# Drift check (used on teacher rewrites)
# --------------------------------------------------------------------------------------------
WORD2DIG = {w: str(i) for i, w in enumerate(NUM)}
UNIT_WORDS = r"\b(engine|ladder|truck|rescue|squad|battalion|command)\b"
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
ORD_WORDS = {"first": 1, **{w: n for n, w in ORD.items()}}


SPOKEN_LETTER = {"bee": "b", "see": "c", "cee": "c", "dee": "d", "gee": "g"}


def numbers_in(text: str) -> list:
    """Number-like tokens (counts, floors, unit numbers, flat ids), spelled or written, without dots:
    '2.2', 'two point two' and 'two two' all give '22'; 'one zero two', 'six hundred two' give '102', '602';
    ordinals count too ('second floor', '2nd floor' give '2'), so a floor change is a number change."""
    s = text.lower()
    s = re.sub(r"\b(no one|anyone|someone|everyone|one of us|the one|one's)\b", " ", s)
    s = re.sub(r"(?<=[a-z0-9])-(?=[a-z0-9])", " ", s)
    s = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", s)
    s = re.sub(r"\b(" + "|".join(ORD_WORDS) + r")\b", lambda m: str(ORD_WORDS[m.group(1)]), s)
    s = re.sub(r"\b(" + "|".join(TENS) + r") (one|two|three|four|five|six|seven|eight|nine)\b",
               lambda m: str(TENS[m.group(1)] + NUM.index(m.group(2))), s)
    s = re.sub(r"\b(" + "|".join(TENS) + r")\b", lambda m: str(TENS[m.group(1)]), s)
    s = re.sub(r"\b(" + "|".join(NUM) + r")\b", lambda m: WORD2DIG[m.group(1)], s)
    s = re.sub(r"(?<=\d) (?:oh|o) (?=\d)", " 0 ", s)
    s = re.sub(r"\b(\d) hundred(?: and)? (\d{1,2})\b", lambda m: str(int(m.group(1)) * 100 + int(m.group(2))), s)
    s = re.sub(r"\b(\d) hundred\b", lambda m: str(int(m.group(1)) * 100), s)
    s = re.sub(r"(\d+) (?:point|dot) (\d+)", r"\1.\2", s)
    s = re.sub(r"\bminus (\d+)", r"-\1", s)
    s = re.sub(r"\b\d(?: \d\b)+", lambda m: m.group(0).replace(" ", ""), s)
    s = re.sub(r"\b(\d+) (bee|see|cee|dee|gee|[a-h])\b", lambda m: m.group(1) + SPOKEN_LETTER.get(m.group(2), m.group(2)), s)
    toks = [t.replace(".", "") for t in re.findall(r"-?\d+(?:\.\d+)?[a-h]?\b", s)]
    return list(dict.fromkeys(toks))          # first-occurrence order: a swap of two counts is drift


# Label-bearing cues: each must be present in the rewrite exactly when it is present in the template line
# (dropping one changes a label, adding one adds a fact). (name, regex, applies to: any|radio|resident|mayday)
CUES = [
    ("side_alpha", r"\balpha\b", "any"), ("side_bravo", r"\bbravo\b", "any"),
    ("side_charlie", r"\bcharlie\b", "any"), ("side_delta", r"\bdelta\b", "any"),
    ("basement", r"\bbasement\b|\bdivision b\b", "any"), ("ground", r"\bground\b", "any"),
    ("smoke", r"\bsmok", "any"), ("window", r"\bwindows?\b|\bbalcon", "any"),
    ("dog", r"\bdogs?\b", "any"), ("cat", r"\bcats?\b", "any"), ("bird", r"\bbirds?\b", "any"),
    ("cannot_walk", r"\b(?:can'?t|cannot|can not|not|unable to)\s+walk", "any"),
    ("hazard_gas", r"\bgas\b", "any"), ("hazard_battery", r"batter", "any"), ("hazard_fuel", r"\bfuel\b", "any"),
    ("hazard_solvent", r"solvent|\bpaint\b", "any"), ("hazard_propane", r"propane", "any"),
    ("hazard_ceiling", r"ceiling", "any"), ("hazard_weak_floor", r"\bweak\b", "any"),
    ("hazard_power_lines", r"power line", "any"),
    ("door_hall", r"\bdoors?\b|\bhall(?:way)?\b|\bcorridor\b", "resident"),
    ("fire", r"\bfire\b(?!\s*(?:department|fighters?))|\bflames?\b", "radio"),
    ("attack", r"\battack|\bwater\b|\bflowing\b|\bline\b|\bhose\b", "radio"),
    ("search", r"\bprimary\b|\bsearch", "radio"), ("help", r"\bhelp\b|\bcut off\b", "radio"),
    ("empty", r"\bnegative\b|\bnobody\b|\bno one\b|\ball clear\b|\bempty\b", "radio"),
    ("way_out", r"\bway out\b|\bexit route\b|\bwhich way\b", "radio"),
    ("exiting", r"\bexit(?:ing)?\b|\bcoming out\b", "radio"),
    ("out_of_building", r"out of the building|\bwe're out\b|\ball (?:members )?out\b|\bare out\b", "radio"),
    ("cause_rit", r"\b(?:lost|disoriented|trapped|pinned|fell|fall|collapsed|entangled|wires?|caught|debris)\b", "mayday"),
    ("cause_ladder", r"\b(?:a|the)\s+ladder\b|\bwindow\b", "mayday"),
    ("cause_hose", r"\bwater\b|\bline\b|\bhose\b", "mayday"),
    ("air", r"\bair\b|\bbottle\b", "mayday"), ("air_low", r"\blow\b", "mayday"),
    ("air_out", r"\bout of air\b|\bno air\b", "mayday"),
]
_CUES = [(n, re.compile(rx), scope) for n, rx, scope in CUES]
# Mayday's own questions echoed into the resident's line (the teacher sees the question in its context)
AGENT_QUESTIONS = re.compile(r"what is your flat|are (?:you|they) (?:still )?inside the building|how many people are|"
                             r"is any(?:one|body) still inside|can every(?:one|body)(?: inside)? walk|"
                             r"is there smoke in|any pets|oxygen tanks inside")


def check_drift(src: str, out: str, names: list, kind: str | None = None) -> str | None:
    """None when the rewrite keeps every fact; else a short reason (first word = reason class)."""
    if not out or len(out) > 3 * len(src) + 80:
        return "empty_or_long"
    a, b = numbers_in(src), numbers_in(out)
    if a != b:
        return f"numbers {a} -> {b}"
    sl, ol = src.lower(), out.lower()
    ua = sorted(set(re.findall(UNIT_WORDS, sl)))
    ub = sorted(set(re.findall(UNIT_WORDS, ol)))
    if ua != ub:
        return f"units {ua} -> {ub}"
    for n in names:
        if n.lower() not in ol:
            return f"name {n} missing"
    if ("mayday" in sl) != ("mayday" in ol):
        return "mayday"
    for kw in ["negative", "can't walk", "not home", "low air", "out of air", "wheelchair", "oxygen"]:
        if (kw in sl) and (kw not in ol):
            return f"keyword {kw}"
    is_mayday = "mayday" in sl
    for name, rx, scope in _CUES:
        if scope == "radio" and kind == "resident" or scope == "resident" and kind != "resident":
            continue
        if scope == "mayday" and not is_mayday:
            continue
        ha, hb = bool(rx.search(sl)), bool(rx.search(ol))
        if ha != hb:
            return f"cue {name} {'dropped' if ha else 'added'}"
    if AGENT_QUESTIONS.search(ol) and not AGENT_QUESTIONS.search(sl):
        return "question echoed"
    return None


# --------------------------------------------------------------------------------------------
# Teacher (OpenAI-compatible): endpoint discovery, async rewrite with cache
# --------------------------------------------------------------------------------------------
REPO = Path(__file__).resolve().parent.parent
TOKEN_FACTORY = "https://api.tokenfactory.nebius.com/v1"

TEACHER_SYSTEM = (
    "You turn a scripted line into what this speaker would really say, as a speech-to-text system would "
    "transcribe it. Use your own wording, not the input's: natural, spoken, under stress. A resident on the phone "
    "may be panicked or non-native: rambling, repeating, broken grammar. A firefighter on the radio is short and "
    "clipped, with fireground jargon. Keep EVERY fact exactly: flat numbers, unit names and numbers, floors, counts "
    "and person names stay written exactly as in the input (digits stay digits: 2.2, 304, Engine 2, Division 3). "
    "Do not add, drop or change any fact, number or name, and add no new information. "
    "Output only the new line, no quotes."
)


def _env() -> dict:
    try:
        from dotenv import dotenv_values
        return {k: v for k, v in dotenv_values(REPO / ".env").items() if v}
    except Exception:
        return {}


def resolve_teacher(log=print, prefer: str = "auto") -> dict | None:
    """prefer: auto = Token Factory (NEBIUS_API_KEY), then the 'teacher' of serve/endpoints.json (Modal);
    token_factory or modal = that endpoint only. None when nothing answers."""
    import httpx
    env = _env()
    cands = []
    if prefer in ("auto", "token_factory"):
        if env.get("NEBIUS_API_KEY"):
            cands.append(("token_factory", env.get("NEBIUS_BASE_URL", TOKEN_FACTORY).rstrip("/"),
                          env["NEBIUS_API_KEY"], env.get("TEACHER_MODEL")))
        else:
            log("teacher: NEBIUS_API_KEY not set in .env, skipping Token Factory")
    ep = REPO / "serve" / "endpoints.json"
    if prefer not in ("auto", "modal"):
        pass
    elif ep.exists():
        try:
            data = json.loads(ep.read_text())
            t = data.get("teacher") or (data.get("endpoints") or {}).get("teacher")
            if isinstance(t, str):
                t = {"url": t}
            if t:
                url = (t.get("base_url") or t.get("url") or "").rstrip("/")
                if url and not url.endswith("/v1"):
                    url = url + "/v1"
                tok = env.get("MAYDAY_SERVE_TOKEN")
                if url and tok:
                    cands.append(("mayday_serve", url, tok, t.get("model")))
                else:
                    log("teacher: serve/endpoints.json has a teacher entry but MAYDAY_SERVE_TOKEN is missing")
        except Exception as e:
            log(f"teacher: cannot read serve/endpoints.json ({type(e).__name__})")
    else:
        log("teacher: serve/endpoints.json not found")
    for name, url, key, model in cands:
        try:
            # Modal scales to zero: the first call wakes the GPU (about 5 min). Modal web endpoints answer
            # 303 to the same URL after 150 s, so follow redirects with a per-hop timeout above 150 s.
            if name == "mayday_serve":
                log("teacher: waking the Modal teacher (cold start can take about 5 min)")
            r = httpx.get(f"{url}/models", headers={"Authorization": f"Bearer {key}"}, follow_redirects=True,
                          timeout=30 if name == "token_factory" else 170)
            if r.status_code != 200:
                log(f"teacher: {name} GET /models -> HTTP {r.status_code}")
                continue
            ids = [m.get("id") for m in r.json().get("data", [])]
            if not model:
                pref = [i for i in ids if i and "nemotron" in i.lower() and "super" in i.lower()]
                pref.sort(key=lambda i: (("3.5" not in i and "3_5" not in i), ("vl" not in i.lower()), i))
                model = pref[0] if pref else None
            if not model or (ids and model not in ids):
                log(f"teacher: {name} has no Nemotron Super model among {len(ids)} models")
                continue
            log(f"teacher: using {name} model {model}")
            return {"name": name, "url": url, "key": key, "model": model}
        except Exception as e:
            log(f"teacher: {name} unreachable ({type(e).__name__})")
    return None


def _clean_out(s: str) -> str:
    s = re.sub(r"<think>.*?</think>", "", s or "", flags=re.S)
    s = s.strip().strip('"').strip("'").strip()
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    return lines[0] if lines else ""


async def teacher_rewrite(utts: list, ep: dict, cache_path: Path, concurrency: int = 64,
                          retries: int = 4, timeout: float = 90.0, log=print) -> dict:
    """Rewrite each Utt.clean once. Returns key -> {"out": str, "ok": bool, "reason": str}.
    Resumable: results already in cache_path are reused; new ones are appended as they finish.
    Each record names the endpoint that wrote it, and only this endpoint's records are reused, so a
    Token Factory run never reports rewrites served elsewhere (records without the field are Token Factory)."""
    import httpx
    cache: dict = {}
    if cache_path.exists():
        for line in cache_path.read_text().splitlines():
            try:
                r = json.loads(line)
                if r.get("endpoint", "token_factory") == ep["name"]:
                    cache[r["key"]] = r
            except Exception:
                pass
    todo, seen = [], set()
    for u in utts:
        k = u.key()
        if (k not in cache or not cache[k].get("out")) and k not in seen:     # new, or an earlier error: (re)try
            seen.add(k)
            todo.append(u)
    for u in utts:                      # re-check cached rewrites with the current drift rules
        r = cache.get(u.key())
        if r and r.get("out"):
            reason = check_drift(u.clean, r["out"], [x for x, k in u.facts if k == "name"], u.kind)
            r["ok"], r["reason"] = reason is None, reason or ""
    log(f"teacher: {len(utts)} utterances, {len(utts) - len(todo)} cached, {len(todo)} to rewrite")
    sem = asyncio.Semaphore(concurrency)
    lock = asyncio.Lock()
    stats = {"done": 0, "err": 0}
    t0 = time.time()
    fh = cache_path.open("a")

    async def one(client, u: Utt):
        names = [s for s, k in u.facts if k == "name"]
        body = {"model": ep["model"], "temperature": 0.9, "max_tokens": 200,
                "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": TEACHER_SYSTEM},
                             {"role": "user", "content": f"Speaker: {u.ctx}\nLine: {u.clean}"}]}
        out, err = "", ""
        async with sem:
            for attempt in range(retries):
                try:
                    r = await client.post(f"{ep['url']}/chat/completions", json=body)
                    if r.status_code == 200:
                        msg = r.json()["choices"][0]["message"]
                        out = _clean_out(msg.get("content") or "")
                        break
                    err = f"http {r.status_code}"
                    if r.status_code == 400 and "chat_template_kwargs" in body:
                        body.pop("chat_template_kwargs")          # endpoint without the thinking switch
                        continue
                    if r.status_code in (400, 401, 403, 404):
                        break
                except Exception as e:
                    err = type(e).__name__
                await asyncio.sleep(min(30, 2 ** attempt + random.random()))
        reason = check_drift(u.clean, out, names, u.kind) if out else (err or "empty")
        rec = {"key": u.key(), "src": u.clean, "out": out, "ok": reason is None, "reason": reason or "",
               "endpoint": ep["name"], "model": ep["model"]}
        async with lock:
            cache[rec["key"]] = rec
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            stats["done"] += 1
            if not out:
                stats["err"] += 1
            if stats["done"] % 50 == 0:
                log(f"teacher: {stats['done']}/{len(todo)} done, {stats['err']} errors, {time.time() - t0:.0f}s")

    headers = {"Authorization": f"Bearer {ep['key']}"}
    limits = httpx.Limits(max_connections=concurrency, max_keepalive_connections=concurrency)
    async with httpx.AsyncClient(headers=headers, timeout=timeout, limits=limits, follow_redirects=True) as client:
        await asyncio.gather(*(one(client, u) for u in todo))
    fh.close()
    return cache
