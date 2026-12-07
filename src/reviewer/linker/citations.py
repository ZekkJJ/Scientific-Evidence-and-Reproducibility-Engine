"""Deterministic, assertion-level citation checks. An assertion passes only if:

1. every evidence ID resolves to an EvidenceAnchor or to an ExecutionReceipt of this run;
2. every anchor belongs to a paper the assertion may cite (its own paper and collection files for a
   dossier; any paper of the collection for the collection summary);
3. the evidence fits the assertion's role (a computed result cites a receipt, a measurement or method
   cites a source location, an erratum cites the notice);
4. every receipt is intact: it has a run_id, a status, and input anchors that still resolve;
5. its quote, if given, occurs in a cited anchor (fuzzy only on OCR/vision pages, strict elsewhere);
6. every number in its text is printed at a cited anchor or equals (within print rounding, allowing
   percent/proportion conversion) a value recorded in a cited receipt or its comparison.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from reviewer.adjudication.models import Assertion
from reviewer.evidence.models import EvidenceAnchor
from reviewer.evidence.quotes import quote_in
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt
from reviewer.ingestion.discovery import COLLECTION_ID
from reviewer.textnorm import printed_numbers

MAX_EXCERPT = 40_000
MAX_VALUES = 5000
_ANCHORISH = re.compile(r"[\w.\-]+:[\w./\-]+(?::[\w./!\-]+)*")
_RUNISH = re.compile(r"\bR-[\w\-]+")


@dataclass
class LinkContext:
    store: EvidenceStore
    allowed_papers: set[str]
    receipts: dict[str, ExecutionReceipt] = field(default_factory=dict)
    comparisons: dict[str, list[ComparisonResult]] = field(default_factory=dict)  # by receipt run_id
    receipt_paper: dict[str, str] = field(default_factory=dict)

    @classmethod
    def for_papers(cls, store: EvidenceStore, paper_ids: Iterable[str], executions: Iterable[Any] = ()) -> "LinkContext":
        ctx = cls(store=store, allowed_papers=set(paper_ids) | {COLLECTION_ID})
        for ex in executions:
            if ex is None:
                continue
            for r in list(ex.receipts) + list(ex.code_receipts):
                ctx.receipts[r.run_id] = r
                ctx.receipt_paper[r.run_id] = ex.paper_id
            for c in ex.comparisons:
                ctx.comparisons.setdefault(c.receipt_run_id, []).append(c)
        return ctx


def _flatten(value: Any, out: list[float]) -> None:
    if len(out) >= MAX_VALUES or isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        if math.isfinite(value):
            out.append(float(value))
    elif isinstance(value, dict):
        for v in value.values():
            _flatten(v, out)
    elif isinstance(value, (list, tuple)):
        for v in value[:MAX_VALUES]:
            _flatten(v, out)
    elif isinstance(value, str):
        out.extend(v for v, _ in printed_numbers(value[:2000]))


def candidate_values(anchors: list[EvidenceAnchor], receipts: list[ExecutionReceipt], ctx: LinkContext) -> list[float]:
    values: list[float] = []
    for a in anchors:
        values.extend(v for v, _ in printed_numbers(a.content_excerpt[:MAX_EXCERPT]))
    for r in receipts:
        _flatten(r.computed_value, values)
        _flatten(r.computed_metadata, values)
        for c in ctx.comparisons.get(r.run_id, []):
            _flatten([c.reported_value, c.recomputed_value, c.delta], values)
        for ia in r.input_anchors:  # literal inputs are printed at the receipt's input anchors
            anchor = ctx.store.resolve(ia)
            if anchor is not None and anchor.source_type in ("pdf_text", "supplement_pdf", "pdf_vision", "excel_cell", "csv", "doc_text"):
                values.extend(v for v, _ in printed_numbers(anchor.content_excerpt[:MAX_EXCERPT]))
    return values


def _ignorable(value: float, half: float) -> bool:
    v = abs(value)
    if half >= 0.5 and v <= 10:  # small integers: claim, item and count words ("claim 2", "Figure 3")
        return True
    return half >= 0.5 and 1900 <= v <= 2100 and float(v).is_integer()  # years


def ungrounded_numbers(text: str, values: list[float]) -> list[str]:
    cleaned = _RUNISH.sub(" ", _ANCHORISH.sub(" ", text))
    bad = []
    pool = [abs(v) for v in values]
    pool += [p * 100 for p in pool if p <= 1.0] + [p / 100 for p in pool]
    for value, half in printed_numbers(cleaned):
        if _ignorable(value, half):
            continue
        target = abs(value)
        tol = half * (1 + 1e-9) + 1e-12 * max(1.0, target)
        if not any(abs(target - c) <= tol for c in pool):
            bad.append(f"{value:g}")
    return bad


def owner(anchor_id: str) -> str:
    return anchor_id.split(":", 1)[0]


def check_assertion(a: Assertion, ctx: LinkContext, *, check_numbers: bool = True, check_role: bool = True) -> list[str]:
    """Return the reasons the assertion fails; an empty list means it passes."""
    errors: list[str] = []
    anchors: list[EvidenceAnchor] = []
    receipts: list[ExecutionReceipt] = []
    for eid in a.evidence_ids:
        if eid in ctx.receipts:
            receipts.append(ctx.receipts[eid])
            continue
        anchor = ctx.store.resolve(eid)
        if anchor is None:
            errors.append(f"evidence {eid!r} does not exist")
        elif anchor.paper_id not in ctx.allowed_papers:
            errors.append(f"evidence {eid!r} belongs to paper {anchor.paper_id!r}, which this section may not cite")
        else:
            anchors.append(anchor)
    if errors:
        return errors
    if check_role:
        if a.evidence_role == "computed_receipt" and not receipts:
            errors.append("a computed result must cite an ExecutionReceipt run_id")
        if a.evidence_role in ("direct_measurement", "method_definition", "erratum_notice") and not anchors:
            errors.append(f"role {a.evidence_role!r} must cite a source location, not only receipts")
    for r in receipts:
        if not r.run_id or not r.status:
            errors.append(f"receipt {r.run_id!r} is incomplete")
        missing = [ia for ia in r.input_anchors if not ctx.store.exists(ia)]
        if missing:
            errors.append(f"receipt {r.run_id} cites input anchors that do not resolve: {missing[:3]}")
    if a.quote and not any(quote_in(anchor, a.quote) for anchor in anchors):
        errors.append("the quote does not occur in any cited anchor")
    if check_numbers:
        bad = ungrounded_numbers(a.text, candidate_values(anchors, receipts, ctx))
        if bad:
            errors.append(f"numbers not found in the cited evidence: {', '.join(bad[:5])}")
    return errors


def evidence_excerpt(eid: str, ctx: LinkContext, focus: str | None = None, width: int = 900) -> str:
    """A short view of one piece of evidence for the semantic checker and repair prompts."""
    if eid in ctx.receipts:
        r = ctx.receipts[eid]
        parts = [f"receipt {r.run_id}: test {r.test_id}, status {r.status}"]
        if r.status == "ok":
            from reviewer.adjudication.formatting import fmt_value

            parts.append(f"computed {fmt_value(r.computed_value, r.computed_metadata.get('scale', 'raw'))}")
            op = r.computed_metadata.get("operation")
            if op:
                parts.append(f"by operator {op}")
        else:
            parts.append(f"reason {r.reason or (r.stderr or '')[:200]}")
        for c in ctx.comparisons.get(eid, [])[:3]:
            parts.append(f"comparison: {c.match_status} vs printed {c.reported_value!r} ({c.notes[:160]})")
        parts.append(f"inputs {', '.join(r.input_anchors[:4])}")
        return "; ".join(parts)
    anchor = ctx.store.resolve(eid)
    if anchor is None:
        return "(does not exist)"
    text = anchor.content_excerpt or ""
    if len(text) <= width:
        return text
    pos = -1
    if focus:
        from reviewer.textnorm import normalize

        low = normalize(text).casefold()
        text = normalize(text)
        for probe in (focus[:60], focus[:30], focus[:15]):
            pos = low.find(normalize(probe).casefold())
            if pos != -1:
                break
    if pos == -1:
        return text[:width] + " [...]"
    start = max(0, pos - width // 3)
    return ("[...] " if start else "") + text[start:start + width] + " [...]"
