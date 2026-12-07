"""Deterministic assertions built from what Pass 3-5 measured. Every number in them comes from an
ExecutionReceipt or is printed at a cited anchor, so they pass the citation linker by construction;
they are what the dossier falls back on when an LLM assertion is stripped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from reviewer.adjudication.corrections import ErratumResolution
from reviewer.adjudication.formatting import fmt_value
from reviewer.adjudication.models import Assertion, EvidenceRole
from reviewer.adjudication.uncertainty import COMPATIBLE, CONTRA, MATCH, RECORD_COUNTS, ClaimAssessment
from reviewer.compiler.claims import CompiledPaper, ConcernItem, ErratumItem
from reviewer.compiler.ir import SIRTestSpec
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, RecheckResult, ReportedValue
from reviewer.execution.run import PaperExecution

_ALT = re.compile(r"alternative (T\d{3,})")
PHRASE = {
    "exact_match": "matches the printed",
    "tolerance_match": "is close to, but does not round exactly to, the printed",
    "compatible_under_assumption": "does not reproduce the printed",
    "mismatch": "does not match the printed",
    "direction_reversed": "has the opposite direction of the printed",
    "unassessable": "could not be compared with the printed",
}


@dataclass
class FactBook:
    """Context for building deterministic assertions for one paper."""

    compiled: CompiledPaper
    execution: PaperExecution | None
    errata: list[ErratumResolution] = field(default_factory=list)
    check: Callable[[Assertion], list[str]] | None = None  # the linker's deterministic check
    counter: dict[str, int] = field(default_factory=dict)

    def spec(self, test_id: str) -> SIRTestSpec | None:
        revised = self.execution.revised_tests if self.execution else []
        return next((t for t in list(self.compiled.tests) + list(revised) if t.test_id == test_id), None)

    def corrected_from(self, test_id: str) -> RecheckResult | None:
        """The re-check whose corrected test is `test_id`, if any."""
        if self.execution is None:
            return None
        return next((r for r in self.execution.rechecks if r.revised_test_id == test_id), None)

    def receipt(self, run_id: str) -> ExecutionReceipt | None:
        return self.execution.receipt(run_id) if self.execution else None

    def erratum(self, eid: str) -> ErratumItem | None:
        return next((e for e in self.compiled.errata if e.erratum_id == eid), None)

    def next_id(self, prefix: str) -> str:
        self.counter[prefix] = self.counter.get(prefix, 0) + 1
        return f"{prefix}{self.counter[prefix]}"

    def make(self, prefix: str, variants: list[str], evidence: list[str], role: EvidenceRole,
             quote: str | None = None) -> Assertion | None:
        """First variant that passes the deterministic linker (detail is dropped from later variants)."""
        evidence = list(dict.fromkeys(e for e in evidence if e))
        if not evidence:
            return None
        for text in variants:
            a = Assertion(assertion_id="tmp", text=text, evidence_ids=evidence, evidence_role=role, quote=quote)
            if self.check is None or not self.check(a):
                return a.model_copy(update={"assertion_id": self.next_id(prefix)})
        return None

    # ------------------------------------------------------------ comparisons

    def _describe(self, test_id: str) -> str:
        spec = self.spec(test_id)
        origin = self.corrected_from(test_id)
        label = f"the re-check's correction of {origin.test_id}" if origin else ""
        desc = "; ".join(x for x in (label, spec.description if spec else "") if x)
        return f"{test_id} ({desc})" if desc else test_id

    def _confirmed(self, cmp: ComparisonResult) -> bool:
        r = self.execution.recheck(cmp.test_id) if self.execution else None
        return r is not None and r.outcome == "method_correct" and r.original_run_id == cmp.receipt_run_id

    def comparison(self, prefix: str, rv: ReportedValue, cmp: ComparisonResult) -> Assertion | None:
        receipt = self.receipt(cmp.receipt_run_id)
        scale = receipt.computed_metadata.get("scale", "raw") if receipt and rv.unit == "percent" else "raw"
        evidence = [cmp.receipt_run_id, rv.anchor]
        alt_tail = alt_short = ""
        if cmp.match_status == COMPATIBLE:
            m = _ALT.search(cmp.notes)
            alt_spec = self.spec(m.group(1)) if m else None
            if alt_spec is not None and self.execution is not None:
                alt_receipt = next((r for r in self.execution.receipts if r.test_id == alt_spec.test_id), None)
                if alt_receipt is not None:
                    evidence.append(alt_receipt.run_id)
                    label = "; ".join(alt_spec.assumptions) or alt_spec.description or alt_spec.operation
                    alt_tail = f"; the alternative {self._describe(alt_spec.test_id)} reproduces it ({label})"
                    alt_short = f"; the alternative {alt_spec.test_id} reproduces it"
        if isinstance(cmp.recomputed_value, dict) and "n_rows_compared" in cmp.recomputed_value:
            v = cmp.recomputed_value
            core = (f"recomputed the reported column {rv.text!r} row by row: {v.get('n_match')} of {v.get('n_rows_compared')} "
                    f"rows agree and {v.get('n_reversed')} are reversed")
        else:
            core = f"recomputed {fmt_value(cmp.recomputed_value, scale)}, which {PHRASE[cmp.match_status]} {rv.text!r}"
        confirm = (" A blind re-check, made without the printed value, found that the test follows the paper's described method."
                   if cmp.match_status in CONTRA and self._confirmed(cmp) else "")
        spec = self.spec(cmp.test_id)
        if cmp.match_status == "mismatch" and spec is not None and spec.operation in RECORD_COUNTS:
            confirm += (" A count of the supplied rows shows which records the file holds, not that the printed total is "
                        "wrong (the file may list only part of the population), so this does not count against the claim.")
        if cmp.match_status in CONTRA and self.corrected_from(cmp.test_id) is not None:
            confirm = (" This corrected test was not itself confirmed by a re-check, so the mismatch is left unchecked and does "
                       "not count against the claim.")
        variants = [f"{self._describe(cmp.test_id)} {core}{alt_tail}.{confirm}", f"{cmp.test_id} {core}{alt_short}.{confirm}",
                    f"{cmp.test_id} {core}.{confirm}", f"{cmp.test_id} {core}."]
        return self.make(prefix, variants, evidence, "computed_receipt")

    def withdrawn(self, prefix: str, rv: ReportedValue, cmp: ComparisonResult, r: RecheckResult) -> Assertion | None:
        """A failed comparison the blind re-check withdrew, shown next to the corrected test when there is one."""
        receipt = self.receipt(cmp.receipt_run_id)
        scale = receipt.computed_metadata.get("scale", "raw") if receipt and rv.unit == "percent" else "raw"
        core = f"recomputed {fmt_value(cmp.recomputed_value, scale)}, which {PHRASE[cmp.match_status]} {rv.text!r}"
        defect = r.defect.strip().rstrip(".")
        if r.outcome == "schema_insufficient":
            why, short = "the supplied files cannot support a faithful recomputation", ""
        elif r.replaced:
            why, short = "the test misread the paper's method or data", f" and replaced it with {r.revised_test_id}"
        else:
            failure = (r.revision_errors[0] if r.revision_errors else "it was rejected").rstrip(".")
            why, short = "the test misread the paper's method or data", f"; its corrected test {r.revised_test_id} was not used ({failure})"
        tail = "so this comparison is withdrawn and does not count against the claim"
        variants = [f"{self._describe(cmp.test_id)} {core}; a blind re-check, made without the printed value, found that {why} "
                    f"({defect}){short}, {tail}." if defect else "",
                    f"{cmp.test_id} {core}; a blind re-check, made without the printed value, found that {why}{short}, {tail}.",
                    f"{cmp.test_id} {core}; a blind re-check found that {why}, {tail}."]
        evidence = [cmp.receipt_run_id, rv.anchor] + ([r.revised_run_id] if r.revised_run_id else [])
        return self.make(prefix, [v for v in variants if v], evidence, "computed_receipt")

    def failed_receipt(self, prefix: str, r: ExecutionReceipt) -> Assertion | None:
        lines = (r.stderr or "").strip().splitlines()
        why = r.reason or (lines[0][:160] if lines else r.status)
        variants = [f"{self._describe(r.test_id)} did not run ({r.status}: {why}).", f"{r.test_id} did not run ({r.status})."]
        return self.make(prefix, variants, [r.run_id], "computed_receipt")

    def code_receipt(self, prefix: str, r: ExecutionReceipt) -> Assertion | None:
        path = r.input_anchors[0].split(":", 1)[1] if r.input_anchors else "supplied code"
        reason = "Docker isolation is unavailable" if r.reason == "isolation_unavailable" else "sandboxed execution is not enabled"
        variants = [f"Supplied code {path} was not executed because {reason}; it was indexed for line-level citation only.",
                    "Supplied code was not executed; it was indexed for line-level citation only."]
        return self.make(prefix, variants, [r.run_id, *r.input_anchors], "computed_receipt")

    def uncompared(self, prefix: str, rv: ReportedValue, cmp: ComparisonResult) -> Assertion | None:
        variants = [f"{self._describe(cmp.test_id)} ran, but its result could not be compared with the printed {rv.text!r}: {cmp.notes[:200]}",
                    f"{cmp.test_id} ran, but its result could not be compared with the printed {rv.text!r}."]
        return self.make(prefix, variants, [cmp.receipt_run_id, rv.anchor], "computed_receipt")

    # ------------------------------------------------------------ errata and concerns

    def erratum_fact(self, prefix: str, res: ErratumResolution) -> Assertion | None:
        e = self.erratum(res.erratum_id)
        if e is None:
            return None
        head = {"resolved": "is already applied in the supplied files", "active": "is not reflected in the supplied files",
                "cannot_check": "could not be checked against the supplied files"}[res.status]
        variants = [f"Erratum {e.erratum_id} ({e.description}) {head}: {res.explanation}",
                    f"Erratum {e.erratum_id} {head}: {res.explanation}", f"Erratum {e.erratum_id} {head}."]
        return self.make(prefix, variants, res.evidence_ids, "erratum_notice", quote=e.quote)

    def concern(self, prefix: str, c: ConcernItem) -> Assertion | None:
        return self.make(prefix, [c.description], [c.anchor], "direct_measurement", quote=c.quote)


# ---------------------------------------------------------------- sections


def data_and_code_items(book: FactBook) -> dict[str, list[Assertion]]:
    out: dict[str, list[Assertion]] = {"verified": [], "failed": [], "could_not_be_run": []}
    ex = book.execution
    if ex is not None:
        for rv, cmp in ex.pairs():
            if rv.role == "original":
                continue
            r = ex.withdrawn(cmp)
            if r is not None:
                a = book.withdrawn("D", rv, cmp, r)
                if a:
                    out["could_not_be_run"].append(a)
                continue
            if cmp.match_status in MATCH or cmp.match_status == COMPATIBLE:
                key = "verified"
            elif cmp.match_status in CONTRA:
                key = "failed"
            else:
                key = "could_not_be_run"
            a = book.comparison("D", rv, cmp) if key != "could_not_be_run" else book.uncompared("D", rv, cmp)
            if a:
                out[key].append(a)
        for r in ex.receipts:
            if r.status != "ok":
                a = book.failed_receipt("D", r)
                if a:
                    out["could_not_be_run"].append(a)
        for r in ex.code_receipts:
            a = book.code_receipt("D", r)
            if a:
                out["could_not_be_run"].append(a)
    for res in book.errata:
        if res.status == "resolved":
            a = book.erratum_fact("D", res)
            if a:
                out["verified"].append(a)
    return out


def claim_facts(book: FactBook, a: ClaimAssessment) -> list[Assertion]:
    facts = []
    for rv, cmp in a.matches + a.compatible + a.contradictions + a.unconfirmed + a.coverage:
        f = book.comparison(f"A{a.claim_id}.", rv, cmp)
        if f:
            facts.append(f)
    for rv, cmp in a.withdrawn:
        r = book.execution.withdrawn(cmp) if book.execution else None
        f = book.withdrawn(f"A{a.claim_id}.", rv, cmp, r) if r else None
        if f:
            facts.append(f)
    for res in a.errata:
        f = book.erratum_fact(f"A{a.claim_id}.", res)
        if f:
            facts.append(f)
    return facts


def documented_problems(book: FactBook, assessments: list[ClaimAssessment]) -> list[Assertion]:
    out = []
    for c in book.compiled.concerns:
        a = book.concern("P", c)
        if a:
            out.append(a)
    for res in book.errata:
        if res.status == "active":
            a = book.erratum_fact("P", res)
            if a:
                out.append(a)
    for ca in assessments:
        for rv, cmp in ca.contradictions:
            a = book.comparison("P", rv, cmp)
            if a:
                out.append(a.model_copy(update={"text": f"Claim {ca.claim_id}: " + a.text}))
        for rv, cmp in ca.compatible:
            a = book.comparison("P", rv, cmp)
            if a:
                out.append(a.model_copy(update={"text": f"Estimator sensitivity, claim {ca.claim_id}: " + a.text}))
    return out


def unreadable_file_facts(book: FactBook, index) -> list[Assertion]:
    """Supplied files that were found but could not be read (e.g. Parquet without pyarrow): never silently dropped."""
    from reviewer.ingestion.ingest import unreadable_files
    out = []
    for u in (unreadable_files(index) if index is not None else []):
        a = book.make("M", [f"The supplied file {u['file']} could not be read ({u['reason']}), so its contents were not checked.",
                            f"The supplied file {u['file']} could not be read, so its contents were not checked."],
                      [u["anchor_id"]], "absence_of_evidence")
        if a:
            out.append(a)
    return out


def missing_information(book: FactBook, assessments: list[ClaimAssessment]) -> list[Assertion]:
    out = []
    for ca in assessments:
        c = ca.claim
        if not c.quote_verified:
            continue
        if ca.scope == "summary_arithmetic":
            a = book.make("M", [f"Claim {c.claim_id} could be checked only against printed or summary-level values; the "
                                f"observation-level data needed to reproduce it fully are not among the supplied files."],
                          [c.anchor] + [cmp.receipt_run_id for _, cmp in (ca.matches + ca.contradictions + ca.compatible)[:2]],
                          "absence_of_evidence")
        elif ca.scope == "unassessable" and c.testable:
            a = book.make("M", [f"No recomputation of claim {c.claim_id} could be built from the supplied files."],
                          [c.anchor], "absence_of_evidence")
        elif ca.scope == "unassessable":
            reason = (c.not_testable_reason or "").strip().rstrip(".")
            variants = [f"Claim {c.claim_id} cannot be tested with the supplied files: {reason}."] if reason else []
            a = book.make("M", variants + [f"Claim {c.claim_id} cannot be tested with the supplied files."],
                          [c.anchor], "absence_of_evidence")
        elif ca.scope == "static_inspection":
            a = book.make("M", [f"Claim {c.claim_id} could only be inspected, not recomputed: the tests or code for it did not run "
                                f"or produced nothing comparable."],
                          [c.anchor] + [r.run_id for r in ca.failed_receipts[:2]], "absence_of_evidence")
        else:
            a = None
        if a:
            out.append(a)
    for ca in assessments:
        for rv, cmp in ca.unreplaced:
            r = book.execution.withdrawn(cmp) if book.execution else None
            defect = (r.defect.strip().rstrip(".") if r else "")
            variants = ([f"Claim {ca.claim_id}: the printed {rv.text!r} could not be recomputed faithfully from the supplied "
                         f"files ({defect})."] if defect else [])
            a = book.make("M", variants + [f"Claim {ca.claim_id}: the printed {rv.text!r} could not be recomputed faithfully "
                                           f"from the supplied files."],
                          [rv.anchor, cmp.receipt_run_id], "absence_of_evidence")
            if a:
                out.append(a)
    for ca in assessments:
        for rv, cmp in ca.unconfirmed:
            a = book.make("M", [f"Claim {ca.claim_id}: the printed {rv.text!r} was not reproduced by the original test or by the "
                                f"re-check's corrected {cmp.test_id}; the review could not establish a faithful recomputation from "
                                f"the supplied files, so this value is unchecked."],
                          [rv.anchor, cmp.receipt_run_id], "absence_of_evidence")
            if a:
                out.append(a)
    for ca in assessments:
        for rv, cmp in ca.coverage:
            a = book.make("M", [f"Claim {ca.claim_id}: {cmp.test_id} counted {fmt_value(cmp.recomputed_value, 'raw')} records in the "
                                f"supplied table where the paper prints {rv.text!r}; the table may cover only part of the "
                                f"population, so the printed total could not be checked against it."],
                          [rv.anchor, cmp.receipt_run_id], "absence_of_evidence")
            if a:
                out.append(a)
    unread = book.compiled.unread_pages
    if unread:
        a = book.make("M", ["Image-only pages without a text layer could not be read, so their content (tables or figures) "
                            "was not checked."], unread[:6], "absence_of_evidence")
        if a:
            out.append(a)
    for res in book.errata:
        if res.status == "cannot_check":
            a = book.erratum_fact("M", res)
            if a:
                out.append(a)
    return out
