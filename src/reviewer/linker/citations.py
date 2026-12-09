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

`absence_errors` adds a narrow check for LLM-written statements that a cited page or file lacks something
(see its comment), and `focused_excerpt` shows a long page around what it is cited for.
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
            for r in list(ex.receipts) + list(ex.code_receipts) + list(getattr(ex, "audit_receipts", [])):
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


# ---------------------------------------------------------------- absence assertions
#
# "p17 does not report the 4.6% rate", "the page shows model definitions rather than the quoted values": an
# assertion that a cited page or file LACKS something. The quote and number checks above cannot catch a false one
# (its quote really is on the page), so it is checked against the anchor's full text: it fails when the numbers it
# calls missing are printed there, or when it calls the claim's values missing and the claim's verified quote is
# there. A statement about "the p17 excerpt" or "the evidence catalogue" describes what the review was shown, not the
# paper, and fails too, as does any absence statement about an excerpt.
# Deliberately narrow: only the noun phrase right after (or, for passives, right before) the absence words counts,
# and only decimals and percentages count as "numbers called missing" (counts such as "12 participants" do not).

_VERB = r"(?:contain|report|show|include|list|print|present|give|provide|state|mention|display)"
_POST_CUE = re.compile(
    rf"\b(?:do(?:es)?\s+not|do(?:es)?n['’]t|did\s+not|didn['’]t|never)\s+(?:\w+ly\s+)?{_VERB}s?\b"
    r"|\b(?:contains|reports|shows|includes|lists|prints|gives|provides|displays)\s+no\b"
    r"|\black(?:s|ing)?\b"
    rf"|\b{_VERB}s?\b[^.;:,]{{0,80}}?\b(?:rather\s+than|instead\s+of)\b", re.I)
_PRE_CUE = re.compile(r"\b(?:is|are|was|were)\s+not\s+(?:shown|reported|printed|given|provided|listed|stated|presented|displayed)\b",
                      re.I)
_LOCATION = re.compile(r"\bp\.?\s?\d+\b|\b(?:pages?|excerpts?|tables?|figures?|fig|files?|csv|sheets?|spreadsheets?|workbooks?|"
                       r"code|scripts?|supplement\w*|appendix|appendices|readme|notice|documents?|sections?|paper|manuscript|"
                       r"article|text)\b", re.I)
_CLAUSE_END = re.compile(r"[.;:,!?](?=\s|$)|\b(?:but|although|though|whereas|while|yet|and|or|because|which|that|so)\b", re.I)
_PREPOSITION = re.compile(r"\b(?:for|of|in|on|at|with|from|to|by|about|around|near|between|under|over|per|vs|versus|across|"
                          r"within|after|before|during|than|among|via)\b", re.I)
_INTERVAL = re.compile(r"\b\d+(?:\.\d+)?\s*%\s*(?:confidence|credible|prediction|uncertainty|tolerance|ci|cri|pi|hdi|hpd)\b", re.I)
_VALUE_TOKEN = re.compile(r"\d[\d,]*\.\d+(?:\s*%)?|\d+(?:\.\d+)?\s*%")
_CLAIM_REF = re.compile(r"\b(?:quoted|claimed|reported|stated|printed|cited|claim['’]?s|these|those)\b", re.I)
_VALUE_NOUN = re.compile(r"\b(?:values?|numbers?|figures?|results?|estimates?|rates?|prices?|statistics?|percentages?|"
                         r"proportions?|amounts?|outputs?|findings?)\b", re.I)
_EXCERPT = re.compile(r"\bexcerpts?\b", re.I)
# the review's own view of the evidence ("the p17 excerpt", "the code excerpt shown in the catalogue"), never the paper's
_META_VIEW = re.compile(r"\bp\.?\s?\d+\s+excerpts?\b|\b(?:page|code|cited|file|table)\s+excerpts?\b"
                        r"|\bexcerpts?\s+(?:shown|supplied|given|provided|available)\b|\bevidence\s+catalogue\b"
                        r"|\b(?:shown|supplied|given|provided|listed)\s+(?:in|by)\s+the\s+catalogue\b", re.I)
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
TABLE_TYPES = ("csv", "excel_sheet", "excel_cell", "rdata_object")  # their full text is a sea of numbers


def _head(text: str) -> str:
    """The noun phrase at the start of `text`: up to the first clause boundary or preposition."""
    cut = len(text)
    for rx in (_CLAUSE_END, _PREPOSITION):
        m = rx.search(text)
        if m:
            cut = min(cut, m.start())
    return text[:cut].strip()


def absence_phrases(sentence: str) -> list[str]:
    """What a sentence says is missing: the noun phrase after 'does not report / lacks / ... rather than', or before
    'is not shown / reported'. Empty when the sentence is not an absence statement."""
    out = [_head(sentence[m.end():]) for m in _POST_CUE.finditer(sentence)]
    for m in _PRE_CUE.finditer(sentence):
        before = sentence[:m.start()]
        starts = [b.end() for b in _CLAUSE_END.finditer(before)]
        out.append(_head(before[starts[-1]:] if starts else before))
    return [p for p in out if p]


def full_text(anchor: EvidenceAnchor, store: EvidenceStore) -> str:
    """An anchor's whole text: a page's text, or every line of a whole text or code file (its own excerpt is only a
    preview). Other anchors (tables, cells, receipts' inputs) keep their excerpt."""
    if (anchor.source_type in ("doc_text", "code_line") and anchor.anchor_id == f"{anchor.paper_id}:{anchor.source_path}"
            and anchor.paper_id in store.indexes):
        index = store.indexes[anchor.paper_id]
        source = next((f for f in index.files if f.source_path == anchor.source_path), None)
        if source is not None:
            try:
                return "\n".join(store._file_lines(index, source))[:MAX_EXCERPT * 5]
            except (OSError, ValueError):
                pass
    return anchor.content_excerpt or ""


def _value_tokens(text: str) -> list[str]:
    """Decimals and percentages printed in `text` (not interval levels such as '95% CI', not small integer
    percentages such as '5%', which pages print for many reasons)."""
    out = []
    for t in _VALUE_TOKEN.findall(_INTERVAL.sub(" ", text)):
        nums = printed_numbers(t)
        if nums and not all(h >= 0.5 and abs(v) <= 10 for v, h in nums):
            out.append(t.strip())
    return out


def _printed_in(token: str, pool: list[float]) -> bool:
    cands = pool + [p * 100 for p in pool if abs(p) <= 1.0] + [p / 100 for p in pool]
    for v, half in printed_numbers(token):
        tol = half * (1 + 1e-9) + 1e-12 * max(1.0, abs(v))
        if any(abs(abs(v) - abs(c)) <= tol for c in cands):
            return True
    return False


def absence_errors(a: Assertion, ctx: LinkContext, claim_quotes: Iterable[str] = ()) -> list[str]:
    """Reasons an assertion that a cited page or file lacks something is false (see the comment above)."""
    from reviewer.evidence.quotes import is_fuzzy
    from reviewer.textnorm import contains, normalize

    if a.text and _META_VIEW.search(normalize(a.text)):
        return ["it describes the review's own excerpt of the evidence, not the paper or its files (an excerpt is only a "
                "short window of a longer page or file)"]
    anchors = [x for e in a.evidence_ids if e not in ctx.receipts and (x := ctx.store.resolve(e)) is not None]
    if not anchors or not a.text:
        return []
    texts: list[tuple[EvidenceAnchor, str]] | None = None
    quotes = [q for q in claim_quotes if q and _value_tokens(q)]
    for sentence in _SENTENCE_END.split(normalize(a.text)):
        phrases = absence_phrases(sentence)
        if not phrases:
            continue
        if _EXCERPT.search(sentence):
            return ["it says an excerpt lacks something: assertions must describe the paper and its files, and an "
                    "excerpt is only a short window of a longer page or file"]
        if not _LOCATION.search(sentence):
            continue
        if texts is None:
            texts = [(x, full_text(x, ctx.store)) for x in anchors]
        pool = [v for x, t in texts if x.source_type not in TABLE_TYPES for v, _ in printed_numbers(t)]
        for phrase in phrases:
            present = [t for t in _value_tokens(phrase) if _printed_in(t, pool)]
            if present:
                return [f"it says {', '.join(present[:3])} is missing, but the cited evidence prints it"]
            if quotes and _CLAIM_REF.search(phrase) and _VALUE_NOUN.search(phrase):
                if any(contains(t, q, fuzzy=is_fuzzy(x)) for q in quotes for x, t in texts):
                    return ["it says the claim's values are missing, but the cited evidence prints the claim's verified "
                            "quote with them"]
    return []


PAGE_WINDOW = 500
MAX_PAGE_WINDOWS = 3


def _focus_position(low: str, focus: str) -> tuple[int, int]:
    """(position, length) of `focus` in the normalized, case-folded page text `low`, or (-1, 0)."""
    from reviewer.textnorm import normalize

    f = normalize(focus).casefold()
    if not f:
        return -1, 0
    if len(f) <= 24:  # a printed value such as '4.6%': whole numbers only, so '4.6' does not hit '14.6'
        lead = r"(?<![\d.])" if f[0].isdigit() else ""
        tail = r"(?![\d])" if f[-1].isdigit() else ""
        m = re.search(lead + re.escape(f) + tail, low)
        return (m.start(), len(f)) if m else (-1, 0)
    for probe in (f[:60], f[:30], f[:15]):
        pos = low.find(probe)
        if pos != -1:
            return pos, len(probe)
    return -1, 0


def focused_excerpt(eid: str, ctx: LinkContext, focuses: Iterable[str], window: int = PAGE_WINDOW,
                    max_windows: int = MAX_PAGE_WINDOWS, fallback_width: int = 350) -> str:
    """A view of a long page built around what it is cited for: up to `max_windows` windows of about `window`
    characters, one around each focus text (claim quotes first, then printed values) that an earlier window does not
    already show, joined with ' [...] '. Without any focus found, the page start (`fallback_width` characters)."""
    from reviewer.textnorm import normalize

    anchor = ctx.store.resolve(eid)
    if anchor is None:
        return "(does not exist)"
    text = normalize(anchor.content_excerpt or "")
    if len(text) <= window * max_windows:
        return text
    low = text.casefold()
    spans: list[list[int]] = []
    for focus in focuses:
        if len(spans) >= max_windows:
            break
        pos, n = _focus_position(low, focus or "")
        if pos == -1 or any(s <= pos and pos + min(n, 40) <= e for s, e in spans):
            continue
        start = max(0, min(pos - window // 4, len(text) - window))
        spans.append([start, start + window])
    if not spans:
        return text[:fallback_width] + " [...]"
    spans.sort()
    merged = [spans[0]]
    for s, e in spans[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    body = " [...] ".join(text[s:e] for s, e in merged)
    return ("[...] " if merged[0][0] > 0 else "") + body + (" [...]" if merged[-1][1] < len(text) else "")


def evidence_excerpt(eid: str, ctx: LinkContext, focus: str | list[str] | None = None, width: int = 900) -> str:
    """A short view of one piece of evidence for the semantic checker and repair prompts: a window around the focus
    text, or around each of several focus texts found in it (an assertion that quotes several places)."""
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
    focuses = [f for f in ([focus] if isinstance(focus, str) else focus or []) if f]
    found: list[tuple[int, int]] = []  # (position, length) of each focus found
    if focuses:
        from reviewer.textnorm import normalize

        text = normalize(text)
        low = text.casefold()
        for f in focuses:
            nf = normalize(f).casefold()
            for probe in (nf[:60], nf[:30], nf[:15]):
                pos = low.find(probe) if probe else -1
                if pos != -1:
                    found.append((pos, len(nf)))
                    break
    if not found:
        return text[:width] + " [...]"
    # one window per focus, each showing its whole focus text: a quote's number is at its end as often as its start
    part = max(width // len(found), 300)
    lead = part // 3
    spans = sorted([max(0, pos - lead), min(len(text), pos + max(n, part - lead))] for pos, n in found)
    merged = [spans[0]]
    for s_, e in spans[1:]:
        if s_ <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s_, e])
    body = " [...] ".join(text[s_:e] for s_, e in merged)
    return ("[...] " if merged[0][0] > 0 else "") + body + (" [...]" if merged[-1][1] < len(text) else "")
