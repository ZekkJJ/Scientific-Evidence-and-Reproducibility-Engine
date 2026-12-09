"""LLM access. The provider is chosen at run time from whichever API key is set; a scripted client serves tests.

Judges bring their own key. Setting ONE of these is enough:

    OPENAI_API_KEY                  -> OpenAI, gpt-6.2-sol (Chat Completions); gpt-6-luna is the budget option
    ANTHROPIC_API_KEY               -> Anthropic, claude-sonnet-5-5 (native Messages API, anthropic SDK)
    GEMINI_API_KEY or GOOGLE_API_KEY -> Google, gemini-4-hydrogen (Gemini's OpenAI-compatible endpoint)
    NEURALWATT_API_KEY              -> Neuralwatt, deepseek-v4.1-flash (the development provider)

With several keys set, the first in that order is used; REVIEWER_LLM_PROVIDER forces one. Every value can still
be overridden per role with REVIEWER_LLM_* (main), VISION_* (image-only pages; defaults to the main model, which
reads images on every provider) or CHEAP_* (used only when no main model is configured): PROVIDER, BASE_URL (any
other OpenAI-compatible endpoint), MODEL, API_KEY, API_KEY_ENV, MAX_TOKENS and REASONING_EFFORT.

Model choice is dynamic. Model names change faster than this code: the gpt-5 family shuts down on 2026-12-11 and
gemini-2.5 shut down on 2026-12-01. So at the first call of a run the client lists the models the key can use (one
request, no tokens) and takes the first preferred model on that list; if none is listed, the newest release of the
same family (a later gpt-*-sol, claude-sonnet-*, gemini-*-hydrogen); if listing fails, the first preferred model. A
call refused because the model does not exist or the key may not use it moves to the next candidate, and the whole
run remembers that. An explicit *_MODEL is used as given.

Reasoning: claim extraction and the blind re-check design the tests everything downstream depends on, so they run
at medium effort; every other call runs at low effort. Reasoning tokens share the max_tokens budget with the answer;
when it runs out (an empty reply, or JSON cut off mid-object) the client retries once at the provider's lowest
effort and remembers the call type, so later calls of that type skip the expensive attempt; once that has happened
for two papers, the rest of the run skips it too.

Portability: each provider gets only the parameters it accepts (OpenAI: max_completion_tokens, no temperature;
Gemini: no response_format, no temperature; Anthropic: output_config.effort, no sampling parameters). If an endpoint
still rejects a parameter (HTTP 400/422 naming it), the client drops or adapts it and remembers that for every later
call. Any other error is raised unchanged.

Rules 5(a) and 5(b): no call ever declares a tool, so no web search or external retrieval is possible (and so no
other people's assessments of the paper can reach it); the model sees only the evidence we put in the prompt. Keys come from the environment or a local `.env` file, never from the repository.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import re
import threading
import time
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)
ROLE_PREFIX = {"main": "REVIEWER_LLM", "cheap": "CHEAP", "vision": "VISION"}
NO_REASONING = "none"
MAX_RETRIES = 3  # the SDK's own quick retries on 429/5xx/timeouts (honouring Retry-After); longer waits are below
# Past the SDK's short retries, a rate limit (429; 503/529 overloaded) pauses every call to that provider: one shared
# cooldown of 10, 20, 40, then 60 s (or the server's Retry-After), and the call tries again. A call gives up only
# after RATE_LIMIT_WAIT_S of rate limiting: a slower review beats a degraded one.
RATE_LIMIT_BASE_S = 10.0
RATE_LIMIT_MAX_S = 60.0
RATE_LIMIT_WAIT_S = 420.0
# claim extraction and the blind re-check design every test: they get more reasoning than the other calls
HIGH_STAKES = {"compile": "medium", "recheck": "medium"}


# ---------------------------------------------------------------- providers


@dataclass(frozen=True)
class Provider:
    """One API provider: how to reach it, which models to prefer and which parameters it accepts. No secrets."""

    name: str
    key_envs: tuple[str, ...]
    api: str  # "openai" (Chat Completions, also Gemini's compatible endpoint) or "anthropic" (Messages API)
    base_url: str | None
    models: tuple[str, ...]  # preference order
    families: tuple[str, ...] = ()  # regexes for later releases found by listing (highest version first)
    prices: dict[str, tuple[float, float]] = field(default_factory=dict, compare=False)  # USD per 1M tokens in/out
    max_key: str = "max_tokens"
    send_temperature: bool = True
    json_mode: bool = True  # send response_format {"type": "json_object"}
    effort: str | None = "low"
    effort_by_kind: dict[str, str] = field(default_factory=dict, compare=False)
    off_effort: str | None = NO_REASONING  # the lowest reasoning the provider accepts (some cannot switch it off)
    # a ceiling, not a charge: claim extraction used 14.5k-27k tokens at low effort on the starter papers and once ran
    # past 32k, and medium effort reasons longer; a model with a lower maximum names it and the client lowers to it
    max_tokens: int = 64000
    key_prefixes: tuple[str, ...] = ()  # to tell a bare REVIEWER_LLM_API_KEY's provider from its format


# Listed prices in USD per million tokens (input, output), taken from the providers' pricing pages on 2026-12-07;
# reasoning tokens bill as output. The cost in run_report.json is an estimate from these prices.
PROVIDERS: dict[str, Provider] = {
    "openai": Provider(
        name="openai", key_envs=("OPENAI_API_KEY",), api="openai", base_url="https://api.openai.com/v1",
        # gpt-6.2-sol by default. Review quality outweighs cost (30 points against 10, and the rules reward speed and
        # cost only "for the same quality"): on the five starter papers gpt-6-luna verified 9 of 29 claims, left 20
        # unassessed and missed a printed statistic that does not follow from the paper's own numbers, at about
        # $0.01 a paper; gpt-6.2-sol costs about $0.21-0.25 a paper. gpt-6-luna stays the documented budget option
        # (REVIEWER_LLM_MODEL=gpt-6-luna). These reasoning models take max_completion_tokens and only the default
        # temperature.
        models=("gpt-6.2-sol", "gpt-6.1-terra", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.1"),
        families=(r"gpt-(\d+)(?:\.(\d{1,2}))?-sol",),
        prices={"gpt-6.2-sol": (2.0, 10.0), "gpt-6.1-terra": (1.0, 5.0), "gpt-5.6-sol": (5.0, 30.0),
                "gpt-5.6-terra": (2.0, 12.0), "gpt-5.1": (1.25, 10.0), "gpt-6.2-astra": (8.0, 40.0),
                "gpt-6-luna": (0.10, 0.50)},
        max_key="max_completion_tokens", send_temperature=False, effort="low", effort_by_kind=HIGH_STAKES,
        off_effort="low", key_prefixes=("sk-",)),
    "anthropic": Provider(
        name="anthropic", key_envs=("ANTHROPIC_API_KEY",), api="anthropic", base_url=None,
        models=("claude-sonnet-5-5", "claude-sonnet-5", "claude-haiku-5-5"),
        families=(r"claude-sonnet-(\d+)(?:-(\d{1,2}))?",),
        prices={"claude-sonnet-5-5": (2.0, 10.0), "claude-sonnet-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50),
                "claude-opus-5-5": (4.0, 20.0)},
        send_temperature=False, json_mode=False, effort="low", effort_by_kind=HIGH_STAKES, off_effort="low",
        key_prefixes=("sk-ant-",)),
    "gemini": Provider(
        name="gemini", key_envs=("GEMINI_API_KEY", "GOOGLE_API_KEY"), api="openai",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        # gemini-4-hydrogen: fast, on the free and paid tiers, and where Google moves its older Flash models.
        # The compatible endpoint documents neither JSON mode nor temperature; Gemini 3/4 cannot switch reasoning off.
        models=("gemini-4-hydrogen", "gemini-3.8-flash", "gemini-flash-latest"),
        families=(r"gemini-(\d+)(?:\.(\d{1,2}))?-hydrogen", r"gemini-(\d+)(?:\.(\d{1,2}))?-flash"),
        # gemini-3.8-flash is $0.75/$3.75 until 2026-12-31, then $1.50/$7.50: the later (upper) price is used
        prices={"gemini-4-hydrogen": (1.50, 7.50), "gemini-3.8-flash": (1.50, 7.50), "gemini-4-neon": (3.0, 15.0),
                "gemini-4-carbon": (4.0, 20.0)},
        send_temperature=False, json_mode=False, effort="low", effort_by_kind=HIGH_STAKES, off_effort="minimal",
        key_prefixes=("AIza", "AQ.")),  # AQ.: the newer Google AI Studio key format
    "neuralwatt": Provider(
        name="neuralwatt", key_envs=("NEURALWATT_API_KEY",), api="openai", base_url="https://api.neuralwatt.com/v1",
        # the model defaults to "high" effort, which can use a whole 16k budget before answering; at "low" its re-check
        # still used the whole 32k budget on every paper of the 2026-12-07 cold run (87-107 s each) before the retry
        # without reasoning answered in about 2 s, so the re-check runs without reasoning from the start
        models=("deepseek-v4.1-flash",), prices={"deepseek-v4.1-flash": (0.15, 0.60)}, effort="low",
        effort_by_kind={"recheck": NO_REASONING}),
}
DETECTION_ORDER = ("openai", "anthropic", "gemini", "neuralwatt")


# Cached prompt tokens, as fractions of the input price (Anthropic, 5-minute cache): a write costs 1.25x, a read
# 0.05x on the models below and 0.1x on the others. Providers that do not report cache use are priced in full.
CACHE_WRITE_SHARE = 1.25
CACHE_READ_SHARE = {"claude-sonnet-5-5": 0.05, "claude-opus-5-5": 0.05}
CACHE_READ_SHARE_DEFAULT = 0.1


def prompt_cost(prompt: int, read: int, write: int, input_price: float, model: str | None) -> float:
    """USD for `prompt` tokens priced at `input_price` per million, of which `read` came from the cache and `write`
    went into it."""
    read_share = CACHE_READ_SHARE.get((model or "").removeprefix("models/"), CACHE_READ_SHARE_DEFAULT)
    fresh = max(prompt - read - write, 0)
    return (fresh + read * read_share + write * CACHE_WRITE_SHARE) * input_price / 1e6


def listed_price(model: str | None) -> tuple[float, float] | None:
    """The listed (input, output) USD price per million tokens of a known model, else None."""
    if not model:
        return None
    model = model.removeprefix("models/")
    for p in PROVIDERS.values():
        if model in p.prices:
            return p.prices[model]
    return None


def load_dotenv(path: str | Path = ".env") -> None:
    """Minimal .env reader: KEY=VALUE lines; never overrides variables already set."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def _norm_url(url: str | None) -> str:
    return (url or "").strip().rstrip("/").lower()


def _getenv(name: str | None) -> str | None:
    return ((os.environ.get(name) or "").strip() or None) if name else None


def _effort(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip().lower()
    return NO_REASONING if v in ("none", "off", "0", "false") else (v or None)


def _call_kind(purpose: str) -> str:
    """'recheck:retry:no-reasoning' -> 'recheck'; 'link:<paper>:entailment:retry' -> 'link:<paper>:entailment'."""
    parts = purpose.split(":")
    while len(parts) > 1 and parts[-1] in ("retry", "no-reasoning", "adapted", "brief"):
        parts.pop()
    return ":".join(parts)


@dataclass(frozen=True)
class LLMConfig:
    role: str
    base_url: str | None
    model: str
    api_key: str = field(repr=False)
    max_tokens: int = 16000
    temperature: float = 0.0
    timeout_s: float = 600.0
    reasoning_effort: str | None = None
    provider: str = "custom"
    api: str = "openai"
    candidates: tuple[str, ...] = ()  # fallback models after `model`
    families: tuple[str, ...] = ()
    discover: bool = False  # list the key's models at the first call and choose from them
    max_key: str = "max_tokens"
    send_temperature: bool = True
    json_mode: bool = True
    effort_by_kind: dict[str, str] = field(default_factory=dict, compare=False)
    off_effort: str | None = NO_REASONING

    def effort_for(self, purpose: str) -> str | None:
        return self.effort_by_kind.get(_call_kind(purpose).split(":")[0], self.reasoning_effort)

    @classmethod
    def from_env(cls, role: str = "main") -> "LLMConfig | None":
        prefix = ROLE_PREFIX[role]
        own = any(_getenv(f"{prefix}_{k}") for k in ("PROVIDER", "BASE_URL", "MODEL", "API_KEY", "API_KEY_ENV"))
        if role == "vision" and not own:
            main = cls.from_env("main")  # every default main model reads images: same provider and model
            return None if main is None else replace(main, role="vision", max_tokens=min(main.max_tokens, 16000))
        if role == "cheap" and not own:
            return None
        cfg = cls._resolve(role, prefix)
        if cfg is None and role == "main":
            cheap = cls.from_env("cheap")  # fall back to the cheap model when no main model is configured
            return None if cheap is None else replace(cheap, role="main")
        return cfg

    @classmethod
    def _resolve(cls, role: str, prefix: str) -> "LLMConfig | None":
        env = lambda k: _getenv(f"{prefix}_{k}")  # noqa: E731
        key = env("API_KEY") or _getenv(env("API_KEY_ENV"))
        base, model, named = env("BASE_URL"), env("MODEL"), (env("PROVIDER") or "").lower() or None
        if named and named not in PROVIDERS:
            raise ValueError(f"{prefix}_PROVIDER={named!r} is not one of: {', '.join(PROVIDERS)}")
        p = PROVIDERS[named] if named else None
        if p is None and base:  # an explicit endpoint that happens to be a known provider keeps its settings
            p = next((q for q in PROVIDERS.values() if q.base_url and _norm_url(q.base_url) == _norm_url(base)), None)
        if p is None and not base and key:  # a bare key: tell the provider from the key's format
            p = next((PROVIDERS[n] for n in ("anthropic", "gemini", "openai") if key.startswith(PROVIDERS[n].key_prefixes)), None)
        if p is None and not base:  # otherwise the first provider whose own key variable is set
            p = next((PROVIDERS[n] for n in DETECTION_ORDER if any(_getenv(k) for k in PROVIDERS[n].key_envs)), None)
        explicit_effort = env("REASONING_EFFORT")
        if p is None:  # any other OpenAI-compatible endpoint: standard parameters only, adapted on refusal
            if not (base and model and key):
                return None
            return cls(role=role, base_url=base, model=model, api_key=key, max_tokens=int(env("MAX_TOKENS") or 16000),
                       reasoning_effort=_effort(explicit_effort))
        key = key or next((v for k in p.key_envs if (v := _getenv(k))), None)
        if not key:
            return None
        return cls(role=role, base_url=base or p.base_url, model=model or p.models[0], api_key=key,
                   max_tokens=int(env("MAX_TOKENS") or p.max_tokens),
                   reasoning_effort=_effort(explicit_effort) if explicit_effort else p.effort,
                   provider=p.name, api=p.api,
                   candidates=() if model else p.models[1:], families=() if model else p.families,
                   discover=not model and os.environ.get("REVIEWER_LLM_DISCOVER", "1") != "0",
                   max_key=p.max_key, send_temperature=p.send_temperature, json_mode=p.json_mode,
                   effort_by_kind={} if explicit_effort else dict(p.effort_by_kind), off_effort=p.off_effort)


# ---------------------------------------------------------------- run-wide model choice

_DISCOVERED: dict[tuple[str, str, str], list[str]] = {}  # (provider, base_url, key fingerprint) -> candidate order
_UNAVAILABLE: set[tuple[str, str]] = set()  # (provider, model) refused during this run
_OVERRUNS: dict[tuple[str, str, str], int] = {}  # (provider, model, call type) -> papers whose reasoning used the budget
RUN_OVERRUNS = 2  # after this many papers' calls of one type overran, later papers skip the expensive attempt
_LOCK = threading.Lock()
_COOLDOWN: dict[str, float] = {}  # provider -> time.monotonic() before which no request is sent
_STREAK: dict[str, int] = {}  # provider -> rate limits in a row

# Prompt openings that several calls of one paper repeat (the paper's text, sent again by each follow-up round).
# Providers that cache only at an explicit marker (Anthropic) mark them; the others cache repeated openings themselves.
SHARED_PREFIX_MIN_CHARS = 4000  # about 1k tokens: shorter openings are not worth a cache write
SHARED_PREFIX_SLOTS = 64
_SHARED: dict[str, None] = {}  # insertion-ordered; the oldest is dropped past SHARED_PREFIX_SLOTS


def share_prefix(text: str) -> None:
    """Declare that several later calls open their user prompt with `text`, so it is worth caching once."""
    if len(text) < SHARED_PREFIX_MIN_CHARS:
        return
    with _LOCK:
        _SHARED.pop(text, None)
        _SHARED[text] = None
        while len(_SHARED) > SHARED_PREFIX_SLOTS:
            _SHARED.pop(next(iter(_SHARED)))


def shared_prefix(user: str) -> str | None:
    """The longest declared opening that `user` starts with, if any."""
    with _LOCK:
        found = [t for t in _SHARED if user.startswith(t)]
    return max(found, key=len) if found else None


def reset_model_cache() -> None:
    with _LOCK:
        _DISCOVERED.clear()
        _UNAVAILABLE.clear()
        _OVERRUNS.clear()
        _COOLDOWN.clear()
        _STREAK.clear()
        _SHARED.clear()


def _rate_limited(exc: Exception) -> bool:
    """429 rate limit, 503 unavailable (Gemini's 'model overloaded') or 529 overloaded (Anthropic): wait and retry."""
    return getattr(exc, "status_code", None) in (429, 503, 529) or type(exc).__name__ in ("RateLimitError", "OverloadedError")


def _retry_after(exc: Exception) -> float | None:
    headers = getattr(getattr(exc, "response", None), "headers", None)
    try:
        value = float(headers.get("retry-after")) if headers is not None and headers.get("retry-after") else None
    except (TypeError, ValueError):
        return None
    return value if value is not None and 0 < value <= 300 else None


def _note_rate_limit(provider: str, hint: float | None) -> float:
    """Start (or extend) the provider's shared cooldown; returns its length in seconds."""
    with _LOCK:
        streak = _STREAK[provider] = _STREAK.get(provider, 0) + 1
        delay = hint or min(RATE_LIMIT_MAX_S, RATE_LIMIT_BASE_S * 2 ** (streak - 1))
        _COOLDOWN[provider] = max(_COOLDOWN.get(provider, 0.0), time.monotonic() + delay)
    return delay


def _wait_cooldown(provider: str) -> None:
    """Sleep out the provider's cooldown, with a little jitter so waiting threads do not all resume at once."""
    with _LOCK:
        wait = _COOLDOWN.get(provider, 0.0) - time.monotonic()
    if wait > 0:
        time.sleep(wait + random.uniform(0, min(3.0, RATE_LIMIT_BASE_S / 3)))


def _version(m: re.Match) -> tuple[int, ...]:
    return tuple(int(g) if g else 0 for g in m.groups())


def choose_models(preferred: list[str] | tuple[str, ...], families: tuple[str, ...], listed: list[str] | None) -> list[str]:
    """Candidate order: preferred models the key can use, then the newest listed releases of the same families,
    then the unlisted preferred models (an alias may work without being listed)."""
    if not listed:
        return list(preferred)
    ids = {m.removeprefix("models/") for m in listed}
    out = [m for m in preferred if m in ids]
    for fam in families:
        rx = re.compile(fam)
        hits = sorted((m for m in ids if rx.fullmatch(m)), key=lambda m: _version(rx.fullmatch(m)), reverse=True)
        out += [m for m in hits if m not in out]
    return out + [m for m in preferred if m not in out]


_UNAVAILABLE_WORDS = ("not found", "does not exist", "not available", "unavailable", "not supported", "no access",
                      "do not have access", "does not have access", "deprecated", "decommissioned", "retired",
                      "invalid model", "unknown model", "not allowed", "permission")


def _model_refused(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    msg = str(getattr(exc, "message", None) or exc).lower()
    return status == 404 or (status in (400, 403) and "model" in msg and any(w in msg for w in _UNAVAILABLE_WORDS))


# ---------------------------------------------------------------- clients


@dataclass
class LLMCallRecord:
    purpose: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    seconds: float
    ok: bool
    error: str | None = None
    # part of prompt_tokens that the provider served from its cache / wrote to it (None: not reported)
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None


class BilledError(RuntimeError):
    """A reply the provider billed but the pipeline cannot use (a refusal): its token counts are still recorded."""

    def __init__(self, message: str, prompt: int | None, completion: int | None, read: int | None, write: int | None):
        super().__init__(message)
        self.tokens = (prompt, completion, read, write)


class LLMClient(Protocol):
    model: str
    records: list[LLMCallRecord]

    def complete(self, system: str, user: str, *, purpose: str, images: list[bytes] | None = None,
                 json_mode: bool = True) -> str: ...


_LIMIT = re.compile(r"(?:at most|maximum(?: value)?(?: is| of)?|max(?:imum)? allowed(?: is)?|up to|less than or equal to|<=)"
                    r"\D{0,30}?(\d{3,7})")
MAX_ADAPTATIONS = 6  # per call: at most one or two per parameter we might send, plus model fallbacks


class _ProviderClient:
    """Shared logic: model choice, reasoning-overrun retries, parameter adaptation and call records."""

    def __init__(self, config: LLMConfig):
        self.config = config
        self.model = config.model
        self.records: list[LLMCallRecord] = []
        self.adaptations: list[str] = []  # what the endpoint refused and how the client adapted
        self._dropped: set[str] = set()
        self._max_tokens = config.max_tokens
        self._exhausted: set[str] = set()  # call types whose reasoning used the whole budget: later calls skip it
        self._candidates: list[str] | None = None
        self._last: dict[str, Any] = {}

    # -- provider-specific
    def _list_models(self) -> list[str]:
        raise NotImplementedError

    def _request(self, system: str, user: str, images: list[bytes] | None, json_mode: bool,
                 effort: str | None) -> tuple[str, bool, int | None, int | None]:
        raise NotImplementedError

    def _adapt(self, exc: Exception) -> str | None:
        return None

    # -- model choice
    def _resolve_models(self) -> None:
        if self._candidates is not None:
            return
        cfg = self.config
        order = [cfg.model, *cfg.candidates]
        if cfg.discover:
            ck = (cfg.provider, cfg.base_url or "", hashlib.sha256(cfg.api_key.encode()).hexdigest()[:12])
            with _LOCK:
                cached = _DISCOVERED.get(ck)
            if cached is None:
                try:
                    listed = self._list_models()
                except Exception as exc:  # listing is an optimisation: fall back to the preference order
                    listed = None
                    self.adaptations.append(f"model list unavailable ({type(exc).__name__}); trying {cfg.model} first")
                cached = choose_models(order, cfg.families, listed)
                with _LOCK:
                    _DISCOVERED.setdefault(ck, cached)
            order = list(cached)
        with _LOCK:
            order = [m for m in order if (cfg.provider, m) not in _UNAVAILABLE] or order
        self._candidates = order
        self.model = order[0]

    def _next_model(self, exc: Exception) -> str | None:
        if not _model_refused(exc) or not self._candidates:
            return None
        with _LOCK:
            _UNAVAILABLE.add((self.config.provider, self.model))
            rest = [m for m in self._candidates if (self.config.provider, m) not in _UNAVAILABLE]
        if not rest:
            return None
        old, self.model = self.model, rest[0]
        return f"model {old} unavailable (HTTP {getattr(exc, 'status_code', '?')}); switched to {self.model}"

    # -- calls
    def complete(self, system: str, user: str, *, purpose: str, images: list[bytes] | None = None, json_mode: bool = True) -> str:
        self._resolve_models()
        kind = _call_kind(purpose)
        effort, off = self.config.effort_for(purpose), self.config.off_effort
        can_switch = bool(effort) and effort != off and "reasoning_effort" not in self._dropped
        run_key = (self.config.provider, self.model, kind.split(":")[0])
        with _LOCK:
            run_wide = _OVERRUNS.get(run_key, 0) >= RUN_OVERRUNS
        if can_switch and (kind in self._exhausted or run_wide):
            # this kind of call already ran out of budget while reasoning (e.g. a JSON retry): do not pay for it twice
            return self._finish(purpose, *self._call(system, user, f"{purpose}:no-reasoning", images, json_mode, off))
        text, truncated = self._call(system, user, purpose, images, json_mode, effort)
        if truncated and can_switch:
            # the reasoning used (nearly) the whole budget: ask again at the lowest effort
            self._exhausted.add(kind)
            with _LOCK:
                _OVERRUNS[run_key] = _OVERRUNS.get(run_key, 0) + 1
            text, truncated = self._call(system, user, f"{purpose}:no-reasoning", images, json_mode, off)
        return self._finish(purpose, text, truncated)

    def _finish(self, purpose: str, text: str, truncated: bool) -> str:
        if truncated:
            raise ReplyCutOff(f"{purpose}: the reply was cut off at max_tokens={self._max_tokens} before it was complete")
        return text

    def _call(self, system: str, user: str, purpose: str, images: list[bytes] | None, json_mode: bool,
              effort: str | None) -> tuple[str, bool]:
        provider = self.config.provider or self.config.base_url or "default"
        attempt, limited_since = 0, None
        while True:
            _wait_cooldown(provider)
            started = time.perf_counter()
            model = self.model
            try:
                out = self._request(system, user, images, json_mode, effort)
                text, truncated, prompt_tokens, completion_tokens = out[:4]
                cache_read, cache_write = out[4] if len(out) > 4 else (None, None)
                with _LOCK:
                    _STREAK[provider] = 0
                break
            except Exception as exc:
                if _rate_limited(exc):
                    limited_since = limited_since if limited_since is not None else started
                    if time.perf_counter() - limited_since < RATE_LIMIT_WAIT_S:
                        delay = _note_rate_limit(provider, _retry_after(exc))
                        self.records.append(LLMCallRecord(purpose, model, None, None, round(time.perf_counter() - started, 2),
                                                          False, f"{type(exc).__name__}: {str(exc)[:200]} [rate limited: "
                                                          f"all calls pause {delay:.0f} s, then this one retries]"))
                        continue
                note = (self._adapt(exc) or self._next_model(exc)) if attempt < MAX_ADAPTATIONS else None
                attempt += 1
                billed = exc.tokens if isinstance(exc, BilledError) else (None, None, None, None)
                self.records.append(LLMCallRecord(purpose, model, billed[0], billed[1], round(time.perf_counter() - started, 2),
                                                  False, f"{type(exc).__name__}: {str(exc)[:300]}" + (f" [adapted: {note}]" if note else ""),
                                                  billed[2], billed[3]))
                if note is None:
                    raise
                self.adaptations.append(note)
                purpose = purpose if purpose.endswith(":adapted") else f"{purpose}:adapted"
        error = None
        if truncated:
            # an empty reply, or a JSON reply cut off mid-object, is unusable: a retry at the same effort would
            # only spend the same budget again
            error = ("empty reply: finish_reason=length" if not text.strip()
                     else f"reply cut off after {len(text)} characters: finish_reason=length")
        self.records.append(LLMCallRecord(purpose, self.model, prompt_tokens, completion_tokens,
                                          round(time.perf_counter() - started, 2), not truncated, error,
                                          cache_read, cache_write))
        return text, truncated


class OpenAICompatibleClient(_ProviderClient):
    """Chat Completions: OpenAI, Gemini's compatible endpoint, Neuralwatt or any other compatible server."""

    def __init__(self, config: LLMConfig):
        from openai import OpenAI

        super().__init__(config)
        self._max_key = config.max_key
        self._none_refused = False  # the endpoint takes reasoning_effort but not the value "none"
        if not config.send_temperature:
            self._dropped.add("temperature")
        if not config.json_mode:
            self._dropped.add("response_format")
        self._client = OpenAI(base_url=config.base_url, api_key=config.api_key, timeout=config.timeout_s,
                              max_retries=MAX_RETRIES)

    def _list_models(self) -> list[str]:
        return [m.id for m in self._client.models.list()]

    def _request(self, system, user, images, json_mode, effort):
        content: Any = user
        if images:
            content = [{"type": "text", "text": user}] + [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(img).decode()}}
                for img in images
            ]
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        kwargs = self._last = self._kwargs(messages, json_mode, effort)
        resp = self._client.chat.completions.create(**kwargs)  # no `tools`: web search is impossible
        usage = getattr(resp, "usage", None)
        choice = resp.choices[0]
        text = choice.message.content or ""
        truncated = getattr(choice, "finish_reason", None) == "length" and (json_mode or not text.strip())
        return text, truncated, getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None)

    def _kwargs(self, messages: list[dict[str, Any]], json_mode: bool, effort: str | None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {"model": self.model, "messages": messages}
        if "temperature" not in self._dropped:
            kwargs["temperature"] = self.config.temperature
        if "max_tokens" not in self._dropped:
            kwargs[self._max_key] = self._max_tokens
        if json_mode and "response_format" not in self._dropped:
            kwargs["response_format"] = {"type": "json_object"}
        if effort == NO_REASONING and self._none_refused:
            effort = "low"  # the lowest effort this endpoint accepts in place of "off"
        if effort and "reasoning_effort" not in self._dropped:
            kwargs["extra_body"] = {"reasoning_effort": effort}
        return kwargs

    def _adapt(self, exc: Exception) -> str | None:
        """If the endpoint refused a parameter we sent (HTTP 400/422 naming it), change it for this and later calls."""
        if getattr(exc, "status_code", None) not in (400, 422):
            return None
        kwargs = self._last
        msg = f"{getattr(exc, 'param', None) or ''} {getattr(exc, 'message', None) or exc}".lower()
        effort = (kwargs.get("extra_body") or {}).get("reasoning_effort")
        if effort and "reasoning" in msg:
            if effort == NO_REASONING and not self._none_refused:
                self._none_refused = True  # try the lowest common value before giving the parameter up
                return "reasoning_effort 'none' refused; trying 'low' instead"
            self._dropped.add("reasoning_effort")
            return "reasoning_effort refused; no longer sent"
        if "response_format" in kwargs and any(k in msg for k in ("response_format", "json_object", "json mode")):
            self._dropped.add("response_format")
            return "response_format refused; JSON is requested in the prompt only"
        if "temperature" in kwargs and "temperature" in msg:
            self._dropped.add("temperature")
            return "temperature refused; the endpoint default is used"
        if self._max_key in kwargs and ("max_tokens" in msg or "max_completion_tokens" in msg):
            if self._max_key == "max_tokens" and "max_completion_tokens" in msg:
                self._max_key = "max_completion_tokens"
                return "max_tokens refused; sending max_completion_tokens instead"
            m = _LIMIT.search(msg)
            if m and 0 < int(m.group(1)) < self._max_tokens:
                self._max_tokens = int(m.group(1))
                return f"{self._max_key} above the endpoint's limit; lowered to {self._max_tokens}"
            self._dropped.add("max_tokens")
            return f"{self._max_key} refused; the endpoint default is used"
        return None


class AnthropicClient(_ProviderClient):
    """Anthropic's native Messages API through the official SDK, streamed (long JSON replies)."""

    def __init__(self, config: LLMConfig):
        import anthropic

        super().__init__(config)
        opts = {"base_url": config.base_url} if config.base_url else {}
        self._client = anthropic.Anthropic(api_key=config.api_key, timeout=config.timeout_s, max_retries=MAX_RETRIES, **opts)

    def _list_models(self) -> list[str]:
        return [m.id for m in self._client.models.list(limit=100)]

    def _request(self, system, user, images, json_mode, effort):
        content: list[dict[str, Any]] = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.standard_b64encode(img).decode()}} for img in images or []]
        prefix = None if images or "cache_control" in self._dropped else shared_prefix(user)
        rest = user[len(prefix):] if prefix else ""
        if prefix and rest.strip():
            # the paper's text, which the follow-up rounds send again: written by the first follow-up, then read at a
            # fraction of the price (the follow-ups share one effort; an effort change empties the messages cache)
            content.append({"type": "text", "text": prefix, "cache_control": {"type": "ephemeral"}})
            content.append({"type": "text", "text": rest})
        elif prefix and effort == self.config.reasoning_effort:
            # the opening call is worth caching only when it runs at the follow-ups' effort
            content.append({"type": "text", "text": user, "cache_control": {"type": "ephemeral"}})
        else:
            content.append({"type": "text", "text": user})
        sys_block: dict[str, Any] = {"type": "text", "text": system}
        if "cache_control" not in self._dropped:
            sys_block["cache_control"] = {"type": "ephemeral"}  # the same instructions open this call for every paper
        kwargs: dict[str, Any] = {"model": self.model, "max_tokens": self._max_tokens, "system": [sys_block],
                                  "messages": [{"role": "user", "content": content}]}
        if effort and "reasoning_effort" not in self._dropped:
            kwargs["output_config"] = {"effort": "low" if effort == NO_REASONING else effort}
        self._last = kwargs
        with self._client.messages.stream(**kwargs) as stream:  # no `tools`: web search is impossible
            msg = stream.get_final_message()
        u = msg.usage
        read = getattr(u, "cache_read_input_tokens", None) or 0
        write = getattr(u, "cache_creation_input_tokens", None) or 0
        prompt = (u.input_tokens or 0) + write + read
        if msg.stop_reason == "refusal":  # billed all the same: the tokens go on the failed call's record
            raise BilledError("the model declined the request (stop_reason=refusal)", prompt, u.output_tokens, read, write)
        text = "".join(getattr(b, "text", "") for b in msg.content if b.type == "text")
        truncated = msg.stop_reason == "max_tokens" and (json_mode or not text.strip())
        return text, truncated, prompt, u.output_tokens, (read, write)

    def _adapt(self, exc: Exception) -> str | None:
        if getattr(exc, "status_code", None) not in (400, 422):
            return None
        msg = str(getattr(exc, "message", None) or exc).lower()
        if "output_config" in self._last and ("effort" in msg or "output_config" in msg):
            self._dropped.add("reasoning_effort")
            return "effort refused; no longer sent"
        if "cache_control" in msg:
            self._dropped.add("cache_control")
            return "prompt caching refused; no longer requested"
        if "max_tokens" in msg:
            m = _LIMIT.search(msg)
            if m and 0 < int(m.group(1)) < self._max_tokens:
                self._max_tokens = int(m.group(1))
                return f"max_tokens above the model's limit; lowered to {self._max_tokens}"
        return None


class ScriptedLLM:
    """Test double: returns queued responses in order and keeps every prompt it was sent."""

    def __init__(self, responses: list[str | dict], model: str = "scripted"):
        self.responses = [r if isinstance(r, str) else json.dumps(r) for r in responses]
        self.model = model
        self.records: list[LLMCallRecord] = []
        self.prompts: list[dict[str, Any]] = []

    def complete(self, system: str, user: str, *, purpose: str, images: list[bytes] | None = None, json_mode: bool = True) -> str:
        self.prompts.append({"system": system, "user": user, "purpose": purpose, "n_images": len(images or [])})
        if not self.responses:
            raise RuntimeError("ScriptedLLM ran out of responses")
        self.records.append(LLMCallRecord(purpose, self.model, len(system + user) // 4, 0, 0.0, True))
        return self.responses.pop(0)


def client_for(config: LLMConfig) -> LLMClient:
    return AnthropicClient(config) if config.api == "anthropic" else OpenAICompatibleClient(config)


def make_client(role: str = "main") -> LLMClient | None:
    load_dotenv()
    cfg = LLMConfig.from_env(role)
    return client_for(cfg) if cfg else None


_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$")


def parse_json(text: str) -> Any:
    s = _FENCE.sub("", text.strip())
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        start, end = s.find("{"), s.rfind("}")
        if start != -1 and end > start:
            return json.loads(s[start:end + 1])
        raise


class ReplyCutOff(RuntimeError):
    """The reply ran past max_tokens at every effort the client tried."""


def complete_json(client: LLMClient, system: str, user: str, model_cls: type[T], *, purpose: str, retries: int = 1,
                  on_cutoff: str | None = None) -> T:
    """Ask for JSON, validate it against `model_cls`; on failure resend once with the error. With `on_cutoff`, a reply
    that ran past the output limit is asked for once more with that note (shorter), without using up a JSON retry."""
    prompt = user
    last: Exception | None = None
    shortened = False
    attempt = 0
    while attempt <= retries:
        try:
            raw = client.complete(system, prompt, purpose=(purpose if attempt == 0 else f"{purpose}:retry")
                                  + (":brief" if shortened else ""))
        except ReplyCutOff:
            if on_cutoff is None or shortened:
                raise
            shortened = True
            prompt = user + "\n\n" + on_cutoff
            continue
        attempt += 1
        try:
            return model_cls.model_validate(parse_json(raw))
        except (json.JSONDecodeError, ValidationError) as exc:
            last = exc
            prompt = (user + "\n\nYour previous reply could not be used: " + str(exc)[:1500]
                      + "\nReply again with one JSON object that follows the schema exactly.")
    raise ValueError(f"{purpose}: no valid JSON after {retries + 1} attempts: {last}")


def records_as_dicts(client: LLMClient | None) -> list[dict[str, Any]]:
    return [asdict(r) for r in (client.records if client else [])]
