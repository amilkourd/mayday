"""Fireground Bench model registry and async OpenAI-compatible client.

Providers:
  openai        the baseline: LLM_BASE_URL / LLM_API_KEY / LLM_MODEL from /Users/amil/mayday/.env
  tokenfactory  Nebius Token Factory (NEBIUS_API_KEY), base https://api.tokenfactory.nebius.com/v1/
  modal         our vLLM endpoints listed in serve/endpoints.json (bearer MAYDAY_SERVE_TOKEN)
  oracle        returns the truth (pipeline check; never shown on the page)

Keys are read from .env at call time and never printed. `python models.py --list` shows the registry,
`python models.py --discover` lists the model ids each live endpoint serves (GET /v1/models).
"""
from __future__ import annotations

import asyncio
import json
import os
import random
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
ENDPOINTS_PATH = ROOT / "serve" / "endpoints.json"
TF_BASE_URL = "https://api.tokenfactory.nebius.com/v1"


def env() -> dict:
    """Environment re-read from .env on every call (keys may be added during the day). Values are never logged."""
    vals = {k: v for k, v in dotenv_values(ENV_PATH).items() if v} if ENV_PATH.exists() else {}
    merged = dict(os.environ)
    merged.update(vals)
    return merged


@dataclass
class ModelSpec:
    id: str                     # short id used in results and on the page
    label: str                  # display name
    provider: str               # openai | tokenfactory | modal | oracle
    base_url: str | None = None
    api_key_env: str | None = None
    model: str | None = None    # API model id; None means "ask GET /v1/models"
    model_hints: tuple = ()     # substrings used to resolve the id from /v1/models
    family: str = ""
    trained: bool = False       # True for Seraph (our fine-tunes)
    active_params_b: float | None = None
    total_params_b: float | None = None
    price_key: str | None = None
    params: dict = field(default_factory=dict)   # extra request fields (reasoning off, temperature...)
    json_mode: bool = True
    max_tokens: int = 700
    max_tokens_field: str = "max_tokens"
    gpu: str | None = None      # self-hosted: Modal GPU name for the cost formula
    hidden: bool = False        # not shown on the page (oracle)
    notes: str = ""
    meta: dict = field(default_factory=dict)

    def public(self) -> dict:
        d = asdict(self)
        d.pop("api_key_env", None)
        if self.provider == "modal":
            # results.json is public (repo and the /bench page bundle): a Modal URL there lets anyone wake a GPU.
            d.pop("base_url", None)
        d["model_hints"] = list(self.model_hints)
        return d


NEMOTRON_OFF = {"temperature": 0, "chat_template_kwargs": {"enable_thinking": False}}


def static_registry() -> dict[str, ModelSpec]:
    e = env()
    reg = {
        "gpt-5.4-mini": ModelSpec(
            id="gpt-5.4-mini", label="GPT-5.4 mini (OpenAI)", provider="openai",
            base_url=(e.get("LLM_BASE_URL") or "https://api.openai.com/v1").rstrip("/"),
            api_key_env="LLM_API_KEY", model=e.get("LLM_MODEL") or "gpt-5.4-mini", family="gpt-5.4",
            price_key="gpt-5.4-mini", params={"reasoning_effort": "none", "temperature": 0},
            max_tokens_field="max_completion_tokens",
            notes="reasoning_effort none (the model default), temperature 0, JSON mode"),
        "gpt-oss-120b": ModelSpec(
            id="gpt-oss-120b", label="gpt-oss-120b (Token Factory)", provider="tokenfactory",
            base_url=TF_BASE_URL, api_key_env="NEBIUS_API_KEY", model="openai/gpt-oss-120b",
            model_hints=("gpt-oss-120b",), family="gpt-oss", active_params_b=5.1, total_params_b=117,
            price_key="gpt-oss-120b", params={"temperature": 0, "reasoning_effort": "low"}, max_tokens=2000,
            notes="reasoning cannot be switched off on gpt-oss: effort low"),
        "nemotron-3.5-lightning": ModelSpec(
            id="nemotron-3.5-lightning", label="Nemotron 3.5 Lightning, untrained (Token Factory)",
            provider="tokenfactory", base_url=TF_BASE_URL, api_key_env="NEBIUS_API_KEY",
            model="nvidia/Nemotron-3_5-Lightning", model_hints=("nemotron-3_5-lightning", "nemotron-3.5-lightning",
                                                                "lightning"),
            family="nemotron-3.5-lightning", active_params_b=3, total_params_b=30,
            price_key="nemotron-3.5-lightning", params=dict(NEMOTRON_OFF), notes="thinking off"),
        "nemotron-3.5-super-vl": ModelSpec(
            id="nemotron-3.5-super-vl", label="Nemotron 3.5 Super VL, untrained (Token Factory)",
            provider="tokenfactory", base_url=TF_BASE_URL, api_key_env="NEBIUS_API_KEY",
            model="nvidia/Nemotron-3.5-Super-VL", model_hints=("nemotron-3.5-super-vl", "nemotron-3_5-super-vl",
                                                               "super-vl"),
            family="nemotron-3.5-super", active_params_b=12, total_params_b=120,
            price_key="nemotron-3.5-super-vl", params=dict(NEMOTRON_OFF), notes="thinking off"),
        "oracle": ModelSpec(id="oracle", label="Oracle (returns the truth)", provider="oracle", hidden=True,
                            notes="pipeline check: every metric should be perfect"),
    }
    return reg


def _guess_family(name: str, hf_model: str = "", role: str = "") -> tuple[str, float | None, float | None, bool]:
    n, h = name.lower(), (hf_model or "").lower()
    trained = n.startswith("seraph") or "lora" in n or "fine-tune" in role.lower() or "lora" in role.lower()
    if "untrained" in role.lower() or "baseline" in role.lower():
        trained = False
    probe = h or n
    if "super" in probe or "120b" in probe:
        return ("nemotron-3.5-super", 12, 120, trained)
    if "lightning" in probe or "30b" in probe or "flash" in n:
        return ("nemotron-3.5-lightning", 3, 30, trained)
    return ("unknown", None, None, trained)


def _pretty_label(name: str, hf_model: str, trained: bool) -> str:
    n = name.lower()
    if n.startswith("seraph"):
        rest = n.split("-", 1)[1] if "-" in n else ""
        nice = {"flash": "Flash", "120b": "120B"}
        return "Seraph " + " ".join(nice.get(w, w.upper() if w[:1].isdigit() else w.title())
                                    for w in rest.split("-") if w) + " (self-hosted)"
    h = hf_model.split("/")[-1]
    if "Lightning" in h:
        base = "Nemotron 3.5 Lightning"
    elif "Super-VL" in h or "Super" in h:
        base = "Nemotron 3.5 Super VL"
    else:
        base = h or name
    if "NVFP4" in h:
        base += " NVFP4"
    return f"{base}, {'fine-tuned' if trained else 'untrained'} (self-hosted)"


def _parse_gpu(g: Any) -> tuple[str | None, int]:
    """'2x B200' -> ('B200', 2); 'RTX-PRO-6000' -> ('RTX-PRO-6000', 1)."""
    if not isinstance(g, str) or not g.strip():
        return None, 1
    m = re.match(r"^\s*(\d+)\s*[x\u00d7*]\s*(.+)$", g.strip(), re.I)
    return (m.group(2).strip(), int(m.group(1))) if m else (g.strip(), 1)


def modal_registry() -> dict[str, ModelSpec]:
    """Endpoints written by the serve part. Accepts {name: url}, {name: {url, ...}} or [{name, url, ...}]."""
    if not ENDPOINTS_PATH.exists():
        return {}
    try:
        raw = json.loads(ENDPOINTS_PATH.read_text())
    except (OSError, ValueError):
        return {}
    items: list[tuple[str, dict]] = []

    def collect(block: Any, status: str | None) -> None:
        if isinstance(block, dict):
            for k, v in block.items():
                v = dict(v) if isinstance(v, dict) else {"url": v}
                if status:
                    v.setdefault("status_group", status)
                items.append((k, v))
        elif isinstance(block, list):
            for v in block:
                if isinstance(v, dict):
                    v = dict(v)
                    if status:
                        v.setdefault("status_group", status)
                    items.append((v.get("name") or v.get("id") or v.get("model") or "endpoint", v))

    if isinstance(raw, dict) and isinstance(raw.get("endpoints"), (list, dict)):
        collect(raw.get("pending"), "pending")
        collect(raw["endpoints"], None)  # a verified entry overrides a pending one of the same name
    else:
        collect(raw, None)
    reg: dict[str, ModelSpec] = {}
    for name, v in items:
        url = v.get("url") or v.get("base_url") or v.get("endpoint")
        if not isinstance(url, str) or not url.startswith("http"):
            continue
        base = url.rstrip("/")
        base = re.sub(r"/chat/completions$", "", base)
        if not base.endswith("/v1"):
            base = base + "/v1"
        fam, act, tot, trained = _guess_family(name, v.get("hf_model", ""), v.get("role", ""))
        mid = re.sub(r"[^a-z0-9.\-]+", "-", name.lower()).strip("-")
        gpu, gpu_count = _parse_gpu(v.get("gpu") or v.get("gpu_type"))
        label = v.get("label") or _pretty_label(name, v.get("hf_model", ""), bool(v.get("trained", trained)))
        meta = {k: v[k] for k in v if k not in ("url", "base_url") and
                not any(x in k.lower() for x in ("token", "key", "secret", "password"))}
        meta["gpu_count"] = gpu_count
        reg[mid] = ModelSpec(
            id=mid, label=label, provider="modal", base_url=base, api_key_env="MAYDAY_SERVE_TOKEN",
            model=v.get("model") or v.get("served_model_name"), family=v.get("family", fam),
            trained=bool(v.get("trained", trained)),
            active_params_b=v.get("active_params_b", act), total_params_b=v.get("total_params_b", tot),
            price_key=v.get("price_key") or "self-hosted", params=dict(NEMOTRON_OFF),
            gpu=gpu, meta=meta, notes="self-hosted vLLM, thinking off")
    return reg


def registry() -> dict[str, ModelSpec]:
    reg = static_registry()
    reg.update(modal_registry())
    return reg


# ---------------------------------------------------------------------------------------------------------------
# Async client
# ---------------------------------------------------------------------------------------------------------------
class MissingKey(RuntimeError):
    pass


_PARAM_NAMES = ("temperature", "reasoning_effort", "response_format", "chat_template_kwargs", "top_p",
                "max_completion_tokens", "max_tokens", "seed")


class Client:
    """One model. Bounded concurrency, retries with backoff, per-call timeout, token usage capture.
    Request fields the server rejects (HTTP 400 naming the field) are dropped once and remembered."""

    def __init__(self, spec: ModelSpec, concurrency: int = 8, timeout: float = 90.0, retries: int = 5):
        self.spec = spec
        self.sem = asyncio.Semaphore(concurrency)
        self.timeout = timeout
        self.retries = retries
        self.dropped: set[str] = set()
        self.resolved_model: str | None = spec.model
        self._http: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()

    def _key(self) -> str | None:
        if not self.spec.api_key_env:
            return None
        return env().get(self.spec.api_key_env)

    def available(self) -> tuple[bool, str]:
        if self.spec.provider == "oracle":
            return True, ""
        if not self.spec.base_url:
            return False, "no base URL"
        if self.spec.api_key_env and not self._key():
            return False, f"{self.spec.api_key_env} not set in .env"
        return True, ""

    async def __aenter__(self):
        limits = httpx.Limits(max_connections=64, max_keepalive_connections=32)
        self._http = httpx.AsyncClient(timeout=httpx.Timeout(self.timeout, connect=20.0), limits=limits)
        return self

    async def __aexit__(self, *a):
        if self._http:
            await self._http.aclose()

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        k = self._key()
        if k:
            h["Authorization"] = f"Bearer {k}"
        return h

    async def list_models(self) -> list[str]:
        assert self._http is not None
        r = await self._http.get(f"{self.spec.base_url}/models", headers=self._headers())
        r.raise_for_status()
        data = r.json()
        return [m.get("id") for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]

    async def resolve_model(self) -> str | None:
        """Check the configured id against GET /v1/models; fall back to the closest id by hint."""
        if self.spec.provider in ("oracle",):
            return None
        async with self._lock:
            if self.spec.provider == "openai":
                return self.resolved_model
            if self.spec.provider == "modal" and self.resolved_model:
                return self.resolved_model  # listing would cold-start a GPU; the serve part names the model
            try:
                ids = await self.list_models()
            except Exception:  # noqa: BLE001 - listing is best effort
                return self.resolved_model
            if self.resolved_model in ids:
                return self.resolved_model
            norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())  # noqa: E731
            hints = [self.spec.model or ""] + list(self.spec.model_hints)
            for h in hints:
                hit = [i for i in ids if h and norm(h) in norm(i)]
                if hit:
                    self.resolved_model = sorted(hit, key=len)[0]
                    return self.resolved_model
            if self.spec.provider == "modal" and ids:
                self.resolved_model = ids[0]
            return self.resolved_model

    def _body(self, messages: list[dict]) -> dict:
        body: dict[str, Any] = {"model": self.resolved_model, "messages": messages}
        for k, v in self.spec.params.items():
            if k not in self.dropped:
                body[k] = v
        mt = self.spec.max_tokens_field
        if mt in self.dropped:
            mt = "max_tokens" if mt == "max_completion_tokens" else "max_completion_tokens"
        body[mt] = self.spec.max_tokens
        if self.spec.json_mode and "response_format" not in self.dropped:
            body["response_format"] = {"type": "json_object"}
        return body

    def _rejected_param(self, status: int, text: str, body: dict) -> str | None:
        if status not in (400, 422):
            return None
        low = text.lower()
        for p in _PARAM_NAMES:
            if p in body and p in low and p not in self.dropped:
                if p in ("max_tokens", "max_completion_tokens"):
                    if "not supported" in low or "unsupported" in low or "use" in low:
                        return p
                    continue
                return p
        if "json" in low and "response_format" in body and "response_format" not in self.dropped:
            return "response_format"
        return None

    async def chat(self, messages: list[dict], truth: Any = None) -> dict:
        """One chat completion. Returns text, latency_s (last attempt, wall clock), usage, attempts, error."""
        if self.spec.provider == "oracle":
            t0 = time.perf_counter()
            text = json.dumps(truth, ensure_ascii=False)
            return {"text": text, "latency_s": time.perf_counter() - t0, "attempts": 1, "error": None,
                    "usage": {"prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0, "cached_tokens": 0},
                    "finish_reason": "stop", "model": "oracle"}
        assert self._http is not None, "use `async with Client(...)`"
        last_err = None
        attempts = 0
        async with self.sem:
            while attempts < self.retries:
                attempts += 1
                body = self._body(messages)
                t0 = time.perf_counter()
                try:
                    r = await self._http.post(f"{self.spec.base_url}/chat/completions", headers=self._headers(),
                                              json=body)
                    dt = time.perf_counter() - t0
                except (httpx.TimeoutException, httpx.TransportError) as ex:
                    last_err = f"{type(ex).__name__}"
                    await asyncio.sleep(min(30, 1.5 * 2 ** attempts) + random.random())
                    continue
                if r.status_code == 200:
                    try:
                        data = r.json()
                    except ValueError:
                        last_err = "bad JSON from server"
                        continue
                    return self._result(data, dt, attempts)
                text = r.text[:2000]
                bad = self._rejected_param(r.status_code, text, body)
                if bad:
                    self.dropped.add(bad)
                    attempts -= 1  # a dropped field is not a failed attempt
                    if len(self.dropped) > 6:
                        attempts = self.retries
                    continue
                if r.status_code in (408, 409, 425, 429, 500, 502, 503, 504, 529):
                    ra = r.headers.get("retry-after")
                    wait = float(ra) if ra and ra.replace(".", "", 1).isdigit() else 1.5 * 2 ** attempts
                    last_err = f"HTTP {r.status_code}"
                    await asyncio.sleep(min(30, wait) + random.random())
                    continue
                return {"text": None, "latency_s": dt, "attempts": attempts, "usage": None,
                        "error": f"HTTP {r.status_code}: {_scrub(text)[:300]}", "finish_reason": None,
                        "model": self.resolved_model}
        return {"text": None, "latency_s": None, "attempts": attempts, "usage": None, "error": last_err,
                "finish_reason": None, "model": self.resolved_model}

    def _result(self, data: dict, dt: float, attempts: int) -> dict:
        ch = (data.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        content = msg.get("content")
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        u = data.get("usage") or {}
        ctd = u.get("completion_tokens_details") or {}
        ptd = u.get("prompt_tokens_details") or {}
        usage = {"prompt_tokens": u.get("prompt_tokens") or 0, "completion_tokens": u.get("completion_tokens") or 0,
                 "reasoning_tokens": (ctd.get("reasoning_tokens") or 0) if isinstance(ctd, dict) else 0,
                 "cached_tokens": (ptd.get("cached_tokens") or 0) if isinstance(ptd, dict) else 0}
        return {"text": content if isinstance(content, str) else "", "latency_s": dt, "attempts": attempts,
                "usage": usage, "error": None, "finish_reason": ch.get("finish_reason"),
                "model": data.get("model") or self.resolved_model}

    async def warmup(self, timeout: float = 480.0) -> tuple[bool, float, str]:
        """One untimed call so scale-to-zero endpoints are warm before latency is measured."""
        if self.spec.provider == "oracle":
            return True, 0.0, ""
        assert self._http is not None
        msgs = [{"role": "system", "content": "Answer with one JSON object."},
                {"role": "user", "content": 'Reply with {"ok": true}.'}]
        t0 = time.perf_counter()
        deadline = t0 + timeout
        err = ""
        while time.perf_counter() < deadline:
            body = self._body(msgs)
            body[self.spec.max_tokens_field if self.spec.max_tokens_field not in self.dropped else "max_tokens"] = 20
            try:
                r = await self._http.post(f"{self.spec.base_url}/chat/completions", headers=self._headers(),
                                          json=body, timeout=httpx.Timeout(max(30.0, deadline - time.perf_counter())))
            except (httpx.TimeoutException, httpx.TransportError) as ex:
                err = type(ex).__name__
                await asyncio.sleep(5)
                continue
            if r.status_code == 200:
                return True, time.perf_counter() - t0, ""
            bad = self._rejected_param(r.status_code, r.text[:2000], body)
            if bad:
                self.dropped.add(bad)
                continue
            err = f"HTTP {r.status_code}: {_scrub(r.text)[:200]}"
            if r.status_code in (401, 403, 404):
                break
            await asyncio.sleep(5)
        return False, time.perf_counter() - t0, err


def _scrub(text: str) -> str:
    """Remove anything that looks like a key from server error text before it is stored."""
    return re.sub(r"(sk|key|tok|Bearer)[-_ ]?[A-Za-z0-9_\-]{12,}", "[redacted]", text or "")


# ---------------------------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------------------------
async def _discover(include_modal: bool = False) -> None:
    for mid, spec in registry().items():
        if spec.provider in ("oracle", "openai") or (spec.provider == "modal" and not include_modal):
            continue
        c = Client(spec)
        ok, why = c.available()
        if not ok:
            print(f"{mid:28s} skipped: {why}")
            continue
        async with c:
            try:
                ids = await c.list_models()
                res = await c.resolve_model()
                print(f"{mid:28s} serves {len(ids)} models; resolved id: {res}")
            except Exception as ex:  # noqa: BLE001
                print(f"{mid:28s} error: {type(ex).__name__}: {_scrub(str(ex))[:200]}")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Fireground Bench model registry")
    ap.add_argument("--list", action="store_true", help="print the registry (no keys)")
    ap.add_argument("--discover", action="store_true", help="GET /v1/models on Token Factory (and Modal with --modal)")
    ap.add_argument("--modal", action="store_true", help="with --discover: also list Modal endpoints (cold-starts GPUs)")
    a = ap.parse_args()
    if a.discover:
        asyncio.run(_discover(a.modal))
    else:
        for mid, spec in registry().items():
            ok, why = Client(spec).available()
            pend = " (pending in serve/endpoints.json)" if spec.meta.get("status_group") == "pending" else ""
            print(f"{mid:28s} {spec.provider:12s} {str(spec.model):36s} "
                  f"{'ready' if ok else 'unavailable: ' + why}{pend}")
