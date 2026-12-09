"""Reader aids for the Markdown dossiers: where each cited id points, and what the citation check did.

The JSON dossier stays the record. These helpers only describe what is already there: each evidence id (a page,
cell, line or computation receipt) gets a plain location ("paper.pdf, page 3") and a short excerpt, and the
firewall counts from run_report.json become one sentence. Nothing here makes a claim about the paper.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from reviewer.adjudication.models import Assertion, CollectionSummary, PaperDossier
from reviewer.linker.citations import LinkContext
from reviewer.textnorm import normalize

MAX_WHAT_CHARS = 180
_PAGE = re.compile(r"^p(\d+)(:vision)?$")
_LINES = re.compile(r"^L(\d+)(?:-L(\d+))?$")
_NB_CELL = re.compile(r"^cell(\d+)$")
STATUS_WORDS = {"exact_match": "matches", "tolerance_match": "matches", "mismatch": "does not match",
                "direction_reversed": "has the opposite sign to", "unassessable": "was not compared with",
                "compatible_under_assumption": "matches, under another estimator,"}


def _short(text: str, limit: int = MAX_WHAT_CHARS) -> str:
    text = normalize(text or "").strip()
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def _printed(v: Any) -> str:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return repr(v)
    return f"{v:g}"


def _where_anchor(eid: str, source_path: str) -> str:
    rest = eid.split(":", 1)[1] if ":" in eid else eid
    if not rest.startswith(source_path):
        return eid
    tail = rest[len(source_path):]
    if tail.startswith("!"):
        return f"{source_path}, cell {tail[1:]}"
    tail = tail.lstrip(":")
    if not tail:
        return source_path
    if m := _PAGE.match(tail):
        return f"{source_path}, page {m.group(1)}" + (" (transcribed from the page image)" if m.group(2) else "")
    if m := _LINES.match(tail):
        return f"{source_path}, line {m.group(1)}" + (f"-{m.group(2)}" if m.group(2) else "")
    if m := _NB_CELL.match(tail):
        return f"{source_path}, notebook cell {m.group(1)}"
    sheet, bang, cell = tail.partition("!")
    if bang:
        return f"{source_path}, sheet {sheet}, cell {cell}"
    return f"{source_path}, {sheet}"


def _where_inputs(anchors: Iterable[str], ctx: LinkContext) -> str:
    places = []
    for a in anchors:
        anchor = ctx.store.resolve(a)
        places.append(_where_anchor(a, anchor.source_path) if anchor is not None else a)
    places = list(dict.fromkeys(places))
    return "; ".join(places[:2]) + (f" (+{len(places) - 2} more)" if len(places) > 2 else "")


def describe(eid: str, ctx: LinkContext, quote: str | None = None) -> tuple[str, str]:
    """(where, what) for one cited id: a receipt or an evidence anchor."""
    if eid in ctx.receipts:
        from reviewer.adjudication.formatting import fmt_value

        r = ctx.receipts[eid]
        op = r.computed_metadata.get("operation") or "supplied code"
        where = f"test {r.test_id} ({op})" + (f" on {_where_inputs(r.input_anchors, ctx)}" if r.input_anchors else "")
        if r.status != "ok":
            return where, _short(f"did not run: {r.reason or (r.stderr or '')}")
        what = f"computed {fmt_value(r.computed_value, r.computed_metadata.get('scale', 'raw'))}"
        comps = ctx.comparisons.get(eid, [])
        if comps:
            c = comps[0]
            what += f"; {STATUS_WORDS.get(c.match_status, c.match_status)} the printed {_printed(c.reported_value)}"
            if len(comps) > 1:
                what += f" (and {len(comps) - 1} more comparison{'s' if len(comps) > 2 else ''})"
        return where, _short(what, 2 * MAX_WHAT_CHARS)
    anchor = ctx.store.resolve(eid)
    if anchor is None:
        return eid, "(not found)"
    where = _where_anchor(eid, anchor.source_path)
    if anchor.source_type in ("pdf_text", "supplement_pdf", "pdf_vision"):
        return where, f"\"{_short(quote)}\"" if quote else ""
    return where, _short(anchor.content_excerpt)


def _walk(obj: Any, out: list[Assertion]) -> None:
    if isinstance(obj, Assertion):
        out.append(obj)
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            _walk(x, out)
    elif hasattr(obj, "__dict__") or hasattr(obj, "model_fields"):
        for name in getattr(type(obj), "model_fields", {}):
            _walk(getattr(obj, name), out)


def _occurs(quote: str, eid: str, ctx: LinkContext) -> bool:
    """The quote is printed at this anchor (an assertion may cite several anchors; its quote is on one of them)."""
    anchor = ctx.store.resolve(eid)
    if anchor is None:
        return False
    probe = normalize(quote).casefold().strip()[:80]
    return bool(probe) and probe in normalize(anchor.content_excerpt or "").casefold()


def cited_sources(doc: PaperDossier | CollectionSummary, ctx: LinkContext) -> list[tuple[str, str, str]]:
    """(id, where, what) for every id the document cites, in order of first citation."""
    assertions: list[Assertion] = []
    _walk(doc, assertions)
    order: dict[str, None] = {}
    quotes: dict[str, str] = {}
    for c in getattr(doc, "main_claims", []):
        for e in c.evidence_ids:
            order.setdefault(e)
    for a in assertions:
        for e in a.evidence_ids:
            order.setdefault(e)
            if a.quote and e not in quotes and e not in ctx.receipts and _occurs(a.quote, e, ctx):
                quotes[e] = a.quote
    several = len({e.split(":", 1)[0] for e in order if e not in ctx.receipts}) > 1
    rows = []
    for e in order:
        try:
            where, what = describe(e, ctx, quotes.get(e))
            if several:
                pid = ctx.receipt_paper.get(e) if e in ctx.receipts else e.split(":", 1)[0]
                where = f"{pid}: {where}" if pid else where
        except Exception:  # a reader aid must never block writing the dossier
            where, what = e, ""
        rows.append((e, where, what))
    return rows


def firewall_sentence(fw: dict[str, Any] | None) -> str:
    """One sentence on what the citation check did for this document."""
    if not fw or not fw.get("checked"):
        return ""
    failed = len(set(fw.get("deterministic_failures") or {}) | set(fw.get("semantic_failures") or {}))
    repaired, replaced = len(fw.get("repaired") or []), len(fw.get("replaced") or [])
    stripped, downgraded = len(fw.get("stripped") or {}), len(fw.get("downgraded") or [])
    status = fw.get("semantic_status", "ok")
    entail = ("statements written by the model also passed an entailment check (does the cited evidence support "
              "the statement?)") if status == "ok" else f"the entailment check did not run ({status})"
    text = (f"**Citation check.** {fw['checked']} statements were checked before this was written. Every statement "
            f"kept passed the deterministic check (the cited page, cell, line or receipt exists, and its quote and "
            f"numbers appear there); {entail}. {failed} failed a check")
    def were(n: int) -> str:
        return "was" if n == 1 else "were"

    fixes = [f"{repaired} {were(repaired)} repaired with a new citation" if repaired else "",
             f"{stripped} {were(stripped)} removed" if stripped else "",
             f"{replaced} passage{'' if replaced == 1 else 's'} {were(replaced)} rewritten from the computation receipts"
             if replaced else "",
             f"{downgraded} claim verdict{'' if downgraded == 1 else 's'} {were(downgraded)} downgraded for lack of evidence"
             if downgraded else ""]
    fixes = [f for f in fixes if f]
    return text + ("; in response " + "; ".join(fixes) + "." if fixes and failed else ".")
