"""Run telemetry: pinned model IDs, wall-clock time per stage, token counts and estimated USD cost.

Prices, in USD per million tokens, come from the environment per role
(REVIEWER_LLM_PRICE_INPUT_PER_MTOK / REVIEWER_LLM_PRICE_OUTPUT_PER_MTOK, and CHEAP_*, VISION_*), or from the
listed price of the model the call actually used (reviewer.llm.PROVIDERS). Without a known price the cost is
reported as null rather than guessed. Speed and cost are scored per paper, so the report
also gives each paper's time, tokens and cost, and the per-paper averages for the run.
"""

from __future__ import annotations

import os
import platform
import sys
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from typing import Any, Iterator

from reviewer.llm import ROLE_PREFIX, LLMConfig, listed_price, prompt_cost


def _env_prices(prefix: str) -> tuple[float, float] | None:
    pin, pout = os.environ.get(f"{prefix}_PRICE_INPUT_PER_MTOK"), os.environ.get(f"{prefix}_PRICE_OUTPUT_PER_MTOK")
    try:
        return (float(pin), float(pout)) if pin and pout else None
    except ValueError:
        return None


def role_prices(role: str, model: str | None = None) -> tuple[float, float] | None:
    """Prices for a call made by `role` with `model`: explicit env prices first, then the model's listed price."""
    prices = _env_prices(ROLE_PREFIX[role])
    if prices is not None:
        return prices
    if role == "main" and model is not None and model == os.environ.get("CHEAP_MODEL"):
        prices = _env_prices("CHEAP")  # main fell back to the cheap model, and so do its prices
        if prices is not None:
            return prices
    return listed_price(model)


class Telemetry:
    def __init__(self) -> None:
        self.started = time.perf_counter()
        self.started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        self.stages: dict[str, float] = defaultdict(float)
        self.paper_stages: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self.calls: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    @contextmanager
    def stage(self, name: str, paper_id: str | None = None) -> Iterator[None]:
        t0 = time.perf_counter()
        try:
            yield
        finally:
            dt = time.perf_counter() - t0
            with self._lock:
                if paper_id is None:
                    self.stages[name] += dt
                else:
                    self.paper_stages[paper_id][name] += dt

    def add_calls(self, paper_id: str, records: list[dict[str, Any]], role: str = "main") -> None:
        with self._lock:
            for r in records:
                self.calls.append({**r, "paper_id": paper_id, "role": r.get("role", role)})

    def report(self, configs: dict[str, LLMConfig | None], extra: dict[str, Any]) -> dict[str, Any]:
        usage: dict[str, dict[str, Any]] = {}
        for c in self.calls:
            u = usage.setdefault(c["model"], {"role": c["role"], "calls": 0, "failed_calls": 0, "prompt_tokens": 0,
                                              "cache_read_tokens": 0, "cache_write_tokens": 0,
                                              "completion_tokens": 0, "seconds": 0.0, "by_purpose": defaultdict(int)})
            u["calls"] += 1
            u["failed_calls"] += 0 if c.get("ok", True) else 1
            u["prompt_tokens"] += c.get("prompt_tokens") or 0
            u["cache_read_tokens"] += c.get("cache_read_tokens") or 0
            u["cache_write_tokens"] += c.get("cache_write_tokens") or 0
            u["completion_tokens"] += c.get("completion_tokens") or 0
            u["seconds"] += c.get("seconds") or 0.0
            u["by_purpose"][str(c.get("purpose", "")).split(":")[0]] += 1
        total_cost: float | None = 0.0
        for model, u in usage.items():
            prices = role_prices(u["role"], model) if u["role"] in ROLE_PREFIX else None
            if prices is None:
                u["usd"] = None
                total_cost = None
            else:
                u["usd"] = self._calls_cost([c for c in self.calls if c["model"] == model])
                u["price_per_mtok"] = {"input": prices[0], "output": prices[1]}
                if u["usd"] is None:
                    total_cost = None
                elif total_cost is not None:
                    total_cost += u["usd"]
            u["by_purpose"] = dict(u["by_purpose"])
            u["seconds"] = round(u["seconds"], 2)
        papers: dict[str, dict[str, Any]] = {}
        for pid in list(dict.fromkeys([*self.paper_stages, *(c["paper_id"] for c in self.calls)])):
            stages = self.paper_stages.get(pid, {})
            calls = [c for c in self.calls if c["paper_id"] == pid]
            papers[pid] = {"stage_seconds": {k: round(v, 2) for k, v in stages.items()},
                           "seconds": round(sum(stages.values()), 2),
                           "llm_calls": len(calls),
                           "prompt_tokens": sum(c.get("prompt_tokens") or 0 for c in calls),
                           "cache_read_tokens": sum(c.get("cache_read_tokens") or 0 for c in calls),
                           "cache_write_tokens": sum(c.get("cache_write_tokens") or 0 for c in calls),
                           "completion_tokens": sum(c.get("completion_tokens") or 0 for c in calls),
                           "estimated_usd": self._calls_cost(calls),
                           # one line per model call (no prompt text): shows where time and tokens went, retries included
                           "calls": [{k: c.get(k) for k in ("purpose", "prompt_tokens", "cache_read_tokens", "cache_write_tokens",
                                                            "completion_tokens",
                                                            "seconds", "ok", "error")}
                                     for c in calls]}
        wall = round(time.perf_counter() - self.started, 2)
        reviewed = [p for p in papers if p != "_collection"]
        n = len(extra.get("papers_reviewed") or reviewed) or 1
        costs = [papers[p]["estimated_usd"] for p in reviewed]
        per_paper = {
            "papers": n,
            "wall_seconds_per_paper": round(wall / n, 2),  # whole run (ingest, concurrency, collection) / papers
            "mean_paper_seconds": round(sum(papers[p]["seconds"] for p in reviewed) / max(len(reviewed), 1), 2),
            "max_paper_seconds": max((papers[p]["seconds"] for p in reviewed), default=0.0),
            "estimated_usd_per_paper": (None if total_cost is None else round(total_cost / n, 6)),
            "max_paper_usd": (None if any(c is None for c in costs) else max(costs, default=0.0)),
        }
        return {
            "started_at": self.started_at,
            "wall_seconds": wall,
            "per_paper": per_paper,
            "stage_seconds": {k: round(v, 2) for k, v in self.stages.items()},
            # the preferred model per role; the models that actually ran are the keys of llm_usage
            "models": {role: (None if cfg is None else {"provider": cfg.provider, "model": cfg.model, "base_url": cfg.base_url})
                       for role, cfg in configs.items()},
            "llm_usage": usage,
            "tokens": {"prompt": sum(u["prompt_tokens"] for u in usage.values()),
                       "cache_read": sum(u["cache_read_tokens"] for u in usage.values()),
                       "cache_write": sum(u["cache_write_tokens"] for u in usage.values()),
                       "completion": sum(u["completion_tokens"] for u in usage.values())},
            "estimated_usd": None if total_cost is None else round(total_cost, 6),
            "cost_note": (None if total_cost is not None else
                          "Set <ROLE>_PRICE_INPUT_PER_MTOK and <ROLE>_PRICE_OUTPUT_PER_MTOK to estimate cost."),
            "papers": papers,
            "environment": {"python": sys.version.split()[0], "platform": platform.platform()},
            **extra,
        }

    @staticmethod
    def _calls_cost(calls: list[dict[str, Any]]) -> float | None:
        total = 0.0
        for c in calls:
            prices = role_prices(c["role"], c.get("model")) if c.get("role") in ROLE_PREFIX else None
            if prices is None:
                return None
            total += prompt_cost(c.get("prompt_tokens") or 0, c.get("cache_read_tokens") or 0,
                                 c.get("cache_write_tokens") or 0, prices[0], c.get("model"))                 + (c.get("completion_tokens") or 0) / 1e6 * prices[1]
        return round(total, 6)
