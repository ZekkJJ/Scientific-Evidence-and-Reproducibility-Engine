"""Shared fixtures for the Milestone 4 tests: a purpose-routed fake LLM and synthetic papers with known truths.

Synthetic truths (tests/synthetic_store.py data): treated arm per-site rates 0.5, 0.75, 0.5 -> median 0.5,
pooled 0.6; control arm 2/6 = 0.333; binomial SE for 6 of 10 = 0.1549.
- claim 1: "50% (median of the three sites)"    -> T001 median: exact match (observation level)
- claim 2: "± 0.15" standard error               -> T002 binomial_se from printed 6 and 10: exact (summary level)
- claim 3: "median response rate ... was 60%"    -> T003 median 0.5 mismatches, T004 pooled 0.6 matches:
                                                     compatible_under_assumption (estimator sensitivity)
- claim 4: "Control patients responded in 40%"   -> T005 pooled control rate 0.333: mismatch
- erratum page: the treated-arm rate was printed as 45%; the correct value is 50% (already applied on p1).
"""

from __future__ import annotations

import fnmatch
import json
from pathlib import Path
from typing import Any, Callable

from reviewer.llm import LLMCallRecord
from tests.synthetic import make_text_pdf
from tests.synthetic_store import CSV_TEXT, PAGE2_TEXT, PAGE_TEXT, TRIAL, build_store

PAGE3_TEXT = ("Correction. In the original version of this article the response rate in the treated arm was given as 45%. "
              "The correct value is 50%, as now stated in the Results.")
PAGE4_TEXT = ("Secondary analyses. Across sites, the median response rate in the treated arm was 60%. "
              "Control patients responded in 40% of cases.")
CLEAN_PAGES = {1: PAGE_TEXT, 2: PAGE2_TEXT}
ALL_PAGES = {1: PAGE_TEXT, 2: PAGE2_TEXT, 3: PAGE3_TEXT, 4: PAGE4_TEXT}

TREATED = {"filters": [{"column": "Arm", "op": "==", "value": "Treated"}]}
CONTROL = {"filters": [{"column": "Arm", "op": "==", "value": "Control"}]}
EVENT = {"event": [{"column": "Responder", "op": "==", "value": "Yes"}]}


class RoutedLLM:
    """Fake LLM: picks a response by matching the call's purpose against fnmatch patterns, in order.

    A route's value may be a dict/str (reused), a list (popped in order), an Exception (raised), or a
    callable (system, user) -> dict/str. Every prompt is kept for assertions."""

    def __init__(self, routes: dict[str, Any], model: str = "routed-test"):
        self.routes = routes
        self.model = model
        self.records: list[LLMCallRecord] = []
        self.prompts: list[dict[str, Any]] = []

    def complete(self, system: str, user: str, *, purpose: str, images=None, json_mode: bool = True) -> str:
        self.prompts.append({"system": system, "user": user, "purpose": purpose})
        for pattern, resp in self.routes.items():
            if fnmatch.fnmatch(purpose, pattern):
                if isinstance(resp, list):
                    if not resp:
                        raise RuntimeError(f"route {pattern!r} exhausted")
                    resp = resp.pop(0)
                if callable(resp) and not isinstance(resp, (dict, str)):
                    resp = resp(system, user)
                if isinstance(resp, BaseException):
                    self.records.append(LLMCallRecord(purpose, self.model, None, None, 0.0, False, str(resp)))
                    raise resp
                text = resp if isinstance(resp, str) else json.dumps(resp)
                self.records.append(LLMCallRecord(purpose, self.model, len(system + user) // 4, len(text) // 4, 0.0, True))
                return text
        raise RuntimeError(f"no route for purpose {purpose!r}")

    def purposes(self) -> list[str]:
        return [p["purpose"] for p in self.prompts]


def all_supported(system: str, user: str) -> dict:
    items = json.loads(user)["items"]
    return {"results": [{"id": i["id"], "supported": True, "reason": "ok"} for i in items]}


def page(pid: str, n: int) -> str:
    return f"{pid}:paper.pdf:p{n}"


def trial(pid: str) -> str:
    return f"{pid}:data/trial.xlsx:Trial"


def compile_draft(pid: str, *, with_conflicts: bool = True, with_erratum: bool = True, concerns: list[dict] | None = None) -> dict:
    p1, p2 = page(pid, 1), page(pid, 2)
    claims = [
        {"claim_id": 1, "statement": "Half of treated patients responded (median across sites).",
         "quote": "The response rate in the treated arm was 50% (median of the three sites)", "anchor": p1, "testable": True,
         "reported_values": [{"text": "50%", "value": 50, "unit": "percent", "relation": "=", "anchor": p1, "test_id": "T001"}]},
        {"claim_id": 2, "statement": "The response rate has a standard error of 0.15.",
         "quote": "The standard error of the response rate was ± 0.15.", "anchor": p1, "testable": True,
         "reported_values": [{"text": "± 0.15", "value": 0.15, "unit": "raw", "relation": "=", "anchor": p1, "test_id": "T002"}]},
    ]
    tests = [
        {"test_id": "T001", "claim_id": 1, "operation": "grouped_rate", "input_evidence": [trial(pid)], "method_evidence": [p2],
         "population": TREATED, "group_by": ["Site"], "aggregation": "median_of_groups", "parameters": EVENT,
         "description": "median over sites of the per-site responder rate in the treated arm"},
        {"test_id": "T002", "claim_id": 2, "operation": "binomial_se", "input_evidence": [p1], "method_evidence": [p1],
         "parameters": {"k": {"literal": 6, "anchor": p1}, "n": {"literal": 10, "anchor": p1}},
         "description": "binomial standard error from the printed responder count and sample size"},
    ]
    out: dict[str, Any] = {"title": "A synthetic trial", "claims": claims, "tests": tests, "errata": [], "concerns": concerns or []}
    if with_conflicts:
        p4 = page(pid, 4)
        claims += [
            {"claim_id": 3, "statement": "The median response rate across sites was 60%.",
             "quote": "Across sites, the median response rate in the treated arm was 60%.", "anchor": p4, "testable": True,
             "reported_values": [{"text": "60%", "value": 60, "unit": "percent", "relation": "=", "anchor": p4, "test_id": "T003"}]},
            {"claim_id": 4, "statement": "Control patients responded in 40% of cases.",
             "quote": "Control patients responded in 40% of cases.", "anchor": p4, "testable": True,
             "reported_values": [{"text": "40%", "value": 40, "unit": "percent", "relation": "=", "anchor": p4, "test_id": "T005"}]},
        ]
        tests += [
            {"test_id": "T003", "claim_id": 3, "operation": "grouped_rate", "input_evidence": [trial(pid)], "method_evidence": [p4],
             "population": TREATED, "group_by": ["Site"], "aggregation": "median_of_groups", "parameters": EVENT,
             "description": "median of per-site responder rates, treated arm"},
            {"test_id": "T004", "claim_id": 3, "operation": "grouped_rate", "input_evidence": [trial(pid)], "method_evidence": [p4],
             "population": TREATED, "aggregation": "pooled", "parameters": EVENT, "alternative_to": "T003",
             "assumptions": ["alternative: pooled rate over all treated patients"], "description": "pooled responder rate, treated arm"},
            {"test_id": "T005", "claim_id": 4, "operation": "grouped_rate", "input_evidence": [trial(pid)], "method_evidence": [p2],
             "population": CONTROL, "aggregation": "pooled", "parameters": EVENT, "description": "pooled responder rate, control arm"},
        ]
    if with_erratum:
        out["errata"] = [{"description": "The treated-arm response rate was corrected from 45% to 50%.",
                          "quote": "the response rate in the treated arm was given as 45%", "anchor": page(pid, 3),
                          "original_text": "45%", "corrected_text": "50%", "corrected_anchor": p1, "claim_id": 1, "test_id": None}]
    return out


def pages_for(pages: dict[int, str]) -> dict[int, dict]:
    return {n: {"text": t, "page_class": "text"} for n, t in pages.items() if n > 2}


def synthetic_store(tmp: Path, pages: dict[int, str] = ALL_PAGES, extra: dict[int, dict] | None = None):
    return build_store(tmp, extra_pages={**pages_for(pages), **(extra or {})})


# ---------------------------------------------------------------- on-disk collection


def _wrap(text: str, width: int = 85) -> str:
    lines, cur = [], ""
    for word in text.split():
        if len(cur) + len(word) + 1 > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return "\n".join(lines + [cur])


def make_trial_paper(folder: Path, pages: dict[int, str] = ALL_PAGES, code: bool = False) -> Path:
    import openpyxl

    make_text_pdf(folder / "paper.pdf", [_wrap(pages[n]) for n in sorted(pages)])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Trial"
    for r, row in enumerate(TRIAL, start=1):
        for c, value in enumerate(row, start=1):
            if value is not None:
                ws.cell(row=r, column=c, value=value)
    (folder / "data").mkdir(parents=True, exist_ok=True)
    wb.save(folder / "data" / "trial.xlsx")
    (folder / "data" / "alleles.csv").write_text(CSV_TEXT, encoding="utf-8")
    if code:
        (folder / "code").mkdir(exist_ok=True)
        (folder / "code" / "analysis.py").write_text("import nonexistent_package\nprint('hi')\n", encoding="utf-8")
    return folder


def routes_for(pid_draft: Callable[[str], dict], adjudicate: Any = None, semantic: Any = all_supported) -> dict[str, Any]:
    """Routes for a whole run: the compile reply is chosen from the paper ID found in the prompt."""

    def compile_reply(system: str, user: str) -> dict:
        pid = user.split("\n", 1)[0].removeprefix("PAPER ").strip()
        return pid_draft(pid)

    return {"compile*": compile_reply, "repair": {"tests": [], "dropped": []}, "adjudicate*": adjudicate or {},
            "link:*:entailment*": semantic, "link:*:repair*": {"assertions": [], "dropped": []},
            "collection*": {}, "recheck*": {"rechecks": []}}
