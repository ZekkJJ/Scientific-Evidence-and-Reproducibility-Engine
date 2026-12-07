"""Errata resolver: is a documented correction already applied in the supplied files, or still an active error?

Evidence, strongest first:
1. a Pass 3 test attached to the erratum: the computed value matches the corrected value (resolved)
   or reproduces the original value (active);
2. the corrected location (`corrected_anchor`) prints the corrected text (resolved) or still the
   original text (active);
3. the main paper prints the corrected text away from the notice (resolved) or only the original (active).
Otherwise the status is `cannot_check`; it is never guessed.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from reviewer.adjudication.formatting import fmt_value
from reviewer.compiler.claims import CompiledPaper, ErratumItem
from reviewer.evidence.quotes import PAGE_TYPES
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.run import PaperExecution
from reviewer.textnorm import compact, contains

MATCH = ("exact_match", "tolerance_match")
ErratumStatus = Literal["resolved", "active", "cannot_check"]
MIN_TEXT_CHARS = 4


class ErratumResolution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    erratum_id: str
    status: ErratumStatus
    explanation: str
    evidence_ids: list[str] = Field(min_length=1)
    claim_id: int | None = None
    test_id: str | None = None
    method: Literal["computed", "corrected_location", "paper_text", "none"] = "none"


def _usable(text: str | None, min_chars: int = MIN_TEXT_CHARS) -> bool:
    """Whole-paper searches need distinctive text; a named corrected location can be checked for short values."""
    return bool(text) and len(compact(text)) >= min_chars


def _by_test(e: ErratumItem, execution: PaperExecution | None) -> ErratumResolution | None:
    if execution is None or not e.test_id:
        return None
    corrected, original = [], []
    for rv, cmp in execution.pairs():
        if cmp.test_id != e.test_id:
            continue
        (original if rv.role == "original" else corrected).append((rv, cmp))
    for rv, cmp in corrected:
        if cmp.match_status in MATCH:
            return ErratumResolution(
                erratum_id=e.erratum_id, status="resolved", method="computed", claim_id=e.claim_id, test_id=e.test_id,
                evidence_ids=[e.anchor, cmp.receipt_run_id, rv.anchor],
                explanation=f"{e.test_id} recomputed {fmt_value(cmp.recomputed_value)} from the supplied files, which agrees with the "
                            f"corrected value {rv.text!r}; the correction is already applied.")
    for rv, cmp in original:
        if cmp.match_status in MATCH:
            return ErratumResolution(
                erratum_id=e.erratum_id, status="active", method="computed", claim_id=e.claim_id, test_id=e.test_id,
                evidence_ids=[e.anchor, cmp.receipt_run_id, rv.anchor],
                explanation=f"{e.test_id} recomputed {fmt_value(cmp.recomputed_value)}, which reproduces the original (uncorrected) value "
                            f"{rv.text!r}; the supplied files still carry the error.")
    for rv, cmp in corrected:
        if cmp.match_status == "direction_reversed":
            return ErratumResolution(
                erratum_id=e.erratum_id, status="active", method="computed", claim_id=e.claim_id, test_id=e.test_id,
                evidence_ids=[e.anchor, cmp.receipt_run_id, rv.anchor],
                explanation=f"{e.test_id} finds the direction of {rv.text!r} reversed in the supplied files; the corrected "
                            f"direction is not reflected.")
    return None


def _by_location(e: ErratumItem, store: EvidenceStore) -> ErratumResolution | None:
    if not e.corrected_anchor:
        return None
    anchor = store.resolve(e.corrected_anchor)
    if anchor is None:
        return None
    text = anchor.content_excerpt
    has_new = _usable(e.corrected_text, 2) and contains(text, e.corrected_text)
    has_old = _usable(e.original_text, 2) and contains(text, e.original_text)
    if has_new and not has_old:
        return ErratumResolution(erratum_id=e.erratum_id, status="resolved", method="corrected_location", claim_id=e.claim_id,
                                 evidence_ids=[e.anchor, e.corrected_anchor],
                                 explanation=f"The corrected text {e.corrected_text!r} is printed at the corrected location.")
    if has_old and not has_new:
        return ErratumResolution(erratum_id=e.erratum_id, status="active", method="corrected_location", claim_id=e.claim_id,
                                 evidence_ids=[e.anchor, e.corrected_anchor],
                                 explanation=f"The location the erratum corrects still prints the original text {e.original_text!r}.")
    return None


def _find_in_main_pages(store: EvidenceStore, pid: str, text: str, exclude: str) -> str | None:
    index = store.indexes[pid]
    notice = store.resolve(exclude)
    for a in index.anchors:
        if a.source_type not in PAGE_TYPES or "page" not in a.location or a.source_path != index.main_pdf:
            continue
        if a.anchor_id == exclude or (notice is not None and a.anchor_id.startswith(exclude)):
            continue
        if contains(a.content_excerpt, text):
            return a.anchor_id
    return None


def _by_paper_text(e: ErratumItem, store: EvidenceStore, pid: str) -> ErratumResolution | None:
    new_at = _find_in_main_pages(store, pid, e.corrected_text, e.anchor) if _usable(e.corrected_text) else None
    old_at = _find_in_main_pages(store, pid, e.original_text, e.anchor) if _usable(e.original_text) else None
    if new_at and not old_at:
        return ErratumResolution(erratum_id=e.erratum_id, status="resolved", method="paper_text", claim_id=e.claim_id,
                                 evidence_ids=[e.anchor, new_at],
                                 explanation=f"The supplied paper prints the corrected text {e.corrected_text!r}.")
    if old_at and not new_at:
        return ErratumResolution(erratum_id=e.erratum_id, status="active", method="paper_text", claim_id=e.claim_id,
                                 evidence_ids=[e.anchor, old_at],
                                 explanation=f"The supplied paper still prints the original text {e.original_text!r}.")
    return None


def resolve_erratum(e: ErratumItem, store: EvidenceStore, pid: str, execution: PaperExecution | None) -> ErratumResolution:
    for check in (lambda: _by_test(e, execution), lambda: _by_location(e, store), lambda: _by_paper_text(e, store, pid)):
        found = check()
        if found is not None:
            return found
    return ErratumResolution(erratum_id=e.erratum_id, status="cannot_check", claim_id=e.claim_id, test_id=e.test_id,
                             evidence_ids=[e.anchor],
                             explanation="The supplied files do not show whether this correction has been applied.")


def resolve_errata(compiled: CompiledPaper, store: EvidenceStore, execution: PaperExecution | None) -> list[ErratumResolution]:
    return [resolve_erratum(e, store, compiled.paper_id, execution) for e in compiled.errata]
