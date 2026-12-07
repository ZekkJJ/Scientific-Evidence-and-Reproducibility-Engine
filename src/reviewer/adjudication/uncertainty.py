"""Calibration rules: how deeply each claim could be checked, and which verdicts the evidence allows.

`verification_scope` is derived from what actually ran, never from the LLM:
- raw_reproduction: a test aggregated observation-level rows of a supplied table and was compared;
- summary_arithmetic: only printed summaries (or values derived from summary columns) were recomputed;
- static_inspection: tests or supplied code exist but nothing could be compared (cannot run, errors);
- unassessable: the supplied evidence cannot test the claim.

Verdict bounds:
- any compared number (match or not) rules out "Cannot be assessed": checking summary arithmetic is
  still evidence, and the missing raw data go to missing_information instead;
- a value reproduced only under an alternative interpretation (compatible_under_assumption) is
  estimator sensitivity: alternatives exist only where the paper's method is ambiguous, so it defaults
  to "Verified" with the sensitivity documented, never to a hard contradiction ("Contradicted" stays
  available for when the paper explicitly names the estimator that fails);
- "Contradicted" needs a mismatch, a reversed direction, or an active erratum; failures to execute
  (cannot_run, isolation_unavailable, errors) never count against a claim;
- values tagged "original" by an erratum are superseded and never count against the claim;
- a failed comparison that the blind re-check withdrew (its test misread the paper's method or data) never
  counts against the claim. When a corrected test ran and reproduces the printed value, that match counts
  instead. When none could be run, or the corrected test fails too (a second reading that no re-check has
  confirmed is not evidence of an error in the paper), that part of the claim is unchecked, so "Cannot be
  assessed" is the default even if other values matched ("Verified" stays allowed for when the unchecked value
  is peripheral to the claim);
- a record count (rows or distinct IDs of a supplied table) that differs from a total printed in the text is a
  coverage question, not a contradiction: the file may list only part of the population (for example only the
  records that have the event) or several records per unit. The gap is reported, the value is left unchecked
  and the bounds are the same as above.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from reviewer.adjudication.corrections import ErratumResolution
from reviewer.adjudication.models import Confidence, Decision, Verdict, VerificationScope
from reviewer.compiler.claims import CompiledClaim, CompiledPaper
from reviewer.compiler.ir import SIRTestSpec
from reviewer.execution.operators import OPERATORS
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, RecheckResult, ReportedValue
from reviewer.execution.run import PaperExecution

MATCH = ("exact_match", "tolerance_match")
CONTRA = ("mismatch", "direction_reversed")
COMPATIBLE = "compatible_under_assumption"
ASSESSABLE = MATCH + CONTRA + (COMPATIBLE,)
ROW_OPERATORS = {"cohort_count", "grouped_rate", "grouped_aggregate", "two_group_test", "correlation", "sign_consistency",
                 "linear_regression", "classification_metrics", "paired_test", "k_group_test"}
RECORD_COUNTS = {"cohort_count"}  # operators whose value is how many records the supplied file holds
CONFIDENCE_ORDER = ("Low", "Medium", "High")
Pair = tuple[ReportedValue, ComparisonResult]


def operator_level(spec: SIRTestSpec) -> str:
    """'raw' when the operator aggregates observation rows of a table, else 'summary'."""
    if spec.operation in ROW_OPERATORS:
        return "raw"
    op = OPERATORS.get(spec.operation)
    if spec.operation == "contingency_test" and op is not None:
        try:
            return "raw" if op.reads_table(op.params.model_validate(spec.parameters)) else "summary"
        except Exception:
            return "summary"
    return "summary"


@dataclass
class ClaimAssessment:
    claim: CompiledClaim
    scope: VerificationScope
    allowed: tuple[Verdict, ...]
    default: Verdict
    matches: list[Pair] = field(default_factory=list)
    contradictions: list[Pair] = field(default_factory=list)
    compatible: list[Pair] = field(default_factory=list)
    uncompared: list[Pair] = field(default_factory=list)
    superseded: list[Pair] = field(default_factory=list)
    withdrawn: list[Pair] = field(default_factory=list)  # failed comparisons the blind re-check withdrew
    unreplaced: list[Pair] = field(default_factory=list)  # ... for which no corrected comparison exists
    unconfirmed: list[Pair] = field(default_factory=list)  # failed comparisons of a corrected test: never counted
    coverage: list[Pair] = field(default_factory=list)  # record counts that differ from a printed total: never counted
    rechecks: list[RecheckResult] = field(default_factory=list)
    failed_receipts: list[ExecutionReceipt] = field(default_factory=list)
    errata: list[ErratumResolution] = field(default_factory=list)
    tests: list[SIRTestSpec] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    @property
    def claim_id(self) -> int:
        return self.claim.claim_id

    @property
    def active_errata(self) -> list[ErratumResolution]:
        return [e for e in self.errata if e.status == "active"]


def _bounds(a: ClaimAssessment) -> tuple[tuple[Verdict, ...], Verdict]:
    contra = bool(a.contradictions or a.active_errata)
    if a.scope == "unassessable":
        return ("Cannot be assessed",), "Cannot be assessed"
    if a.scope == "static_inspection":
        return ("Cannot be assessed",), "Cannot be assessed"
    if contra and (a.matches or a.compatible) and not a.active_errata:
        # part of the claim holds: the adjudicator may judge the failed check peripheral; an active erratum
        # (the authors' own correction, not applied in the supplied files) always leaves the claim contradicted
        return ("Contradicted", "Verified"), "Contradicted"
    if contra:
        return ("Contradicted",), "Contradicted"
    if a.unreplaced or a.unconfirmed or a.coverage:
        # a value that could not be recomputed faithfully from the supplied files: that part of the claim is unchecked
        return ("Cannot be assessed", "Verified"), "Cannot be assessed"
    if a.compatible:
        return ("Verified", "Contradicted"), "Verified"
    return ("Verified",), "Verified"


def is_record_count_gap(cmp: ComparisonResult, specs: dict[str, SIRTestSpec]) -> bool:
    spec = specs.get(cmp.test_id)
    return cmp.match_status == "mismatch" and spec is not None and spec.operation in RECORD_COUNTS


def assess_claim(claim: CompiledClaim, compiled: CompiledPaper, execution: PaperExecution | None,
                 errata: list[ErratumResolution]) -> ClaimAssessment:
    cid = claim.claim_id
    all_tests = execution.all_tests(compiled) if execution is not None else list(compiled.tests)
    specs = {t.test_id: t for t in all_tests}
    a = ClaimAssessment(claim=claim, scope="unassessable", allowed=(), default="Cannot be assessed")
    a.tests = [t for t in all_tests if t.claim_id == cid]
    a.errata = [e for e in errata if e.claim_id == cid]
    levels = set()
    if execution is not None:
        pairs = execution.pairs()
        a.rechecks = [r for r in execution.rechecks if r.claim_id == cid]
        revised = {t.test_id for t in execution.revised_tests}
        for rv, cmp in pairs:
            if cmp.claim_id != cid:
                continue
            if rv.role == "original":
                a.superseded.append((rv, cmp))
                continue
            r = execution.withdrawn(cmp)
            if r is not None:
                a.withdrawn.append((rv, cmp))
                if not any(c.test_id == r.revised_test_id and c.match_status in ASSESSABLE for _, c in pairs):
                    a.unreplaced.append((rv, cmp))
                continue
            if cmp.match_status in CONTRA and cmp.test_id in revised:
                a.unconfirmed.append((rv, cmp))
                continue
            if is_record_count_gap(cmp, specs):
                a.coverage.append((rv, cmp))
                continue
            bucket = (a.matches if cmp.match_status in MATCH else a.contradictions if cmp.match_status in CONTRA
                      else a.compatible if cmp.match_status == COMPATIBLE else a.uncompared)
            bucket.append((rv, cmp))
            if cmp.match_status in ASSESSABLE and cmp.test_id in specs:
                levels.add(operator_level(specs[cmp.test_id]))
        a.failed_receipts = [r for r in execution.receipts if r.claim_id == cid and r.status != "ok"]
    has_code = bool(execution and execution.code_receipts)
    if levels:
        a.scope = "raw_reproduction" if "raw" in levels else "summary_arithmetic"
        a.reasons.append(f"compared {len(a.matches) + len(a.contradictions) + len(a.compatible)} reported value(s) "
                         f"at {'observation' if a.scope == 'raw_reproduction' else 'summary'} level")
    elif claim.testable and (a.tests or a.uncompared or a.failed_receipts or has_code or a.errata):
        a.scope = "static_inspection"
        a.reasons.append("tests or supplied code exist, but no reported value could be compared")
    else:
        a.reasons.append(claim.not_testable_reason or "no test of this claim could be built from the supplied files")
    if a.withdrawn:
        replaced = len(a.withdrawn) - len(a.unreplaced)
        text = (f"a blind re-check (made without the printed values) withdrew {len(a.withdrawn)} failed comparison(s) "
                f"whose test misread the paper's method or data")
        if replaced:
            text += f"; {replaced} were recomputed by a corrected test"
        if a.unreplaced:
            text += f"; {len(a.unreplaced)} could not be recomputed faithfully from the supplied files"
        a.reasons.append(text)
    if a.unconfirmed:
        a.reasons.append(f"{len(a.unconfirmed)} value(s) failed again under the re-check's corrected test; a second reading "
                         f"that no re-check confirmed does not count against the claim, so they are left unchecked")
    if a.coverage:
        a.reasons.append(f"{len(a.coverage)} record count(s) of a supplied table differ from the printed total; a count of "
                         f"the rows shows which records the file holds (it may list only part of the population), not that "
                         f"the paper's total is wrong, so they are left unchecked")
    confirmed = [r for r in a.rechecks if r.outcome == "method_correct"]
    if confirmed and a.contradictions:
        a.reasons.append("a blind re-check confirmed that the failed test follows the paper's described method")
    if a.compatible:
        a.reasons.append("a reported value is reproduced only under an alternative interpretation (estimator sensitivity)")
    if a.active_errata:
        a.reasons.append("an erratum affecting this claim is not reflected in the supplied files")
    a.allowed, a.default = _bounds(a)
    return a


def assess_paper(compiled: CompiledPaper, execution: PaperExecution | None,
                 errata: list[ErratumResolution]) -> list[ClaimAssessment]:
    return [assess_claim(c, compiled, execution, errata) for c in compiled.claims]


def clamp_verdict(proposed: str | None, a: ClaimAssessment) -> tuple[Verdict, str | None]:
    """Keep the LLM's verdict if the evidence allows it; otherwise use the deterministic default."""
    if proposed in a.allowed:
        return proposed, None  # type: ignore[return-value]
    return a.default, (f"verdict {proposed!r} is not allowed by the checks ({', '.join(a.allowed)}); "
                       f"set to {a.default!r}")


# ---------------------------------------------------------------- recommendation bounds


def recommendation_bounds(verdicts: list[Verdict], active_errata: int, problems: int) -> tuple[tuple[Decision, ...], Decision]:
    n = len(verdicts) or 1
    if "Contradicted" in verdicts or active_errata:
        many = verdicts.count("Contradicted") * 2 > n
        return (("Reject", "Major revision") if many else ("Major revision", "Reject")), ("Reject" if many else "Major revision")
    if verdicts.count("Cannot be assessed") * 2 > n:
        return ("Major revision", "Minor revision"), "Major revision"
    if all(v == "Verified" for v in verdicts) and not problems:
        return ("Accept", "Minor revision"), "Accept"
    return ("Minor revision", "Major revision"), "Minor revision"


def confidence_cap(assessments: list[ClaimAssessment], degraded: bool = False) -> Confidence:
    if degraded or not assessments:
        return "Low"
    compared = sum(a.scope in ("raw_reproduction", "summary_arithmetic") for a in assessments)
    unassessable = sum(a.scope == "unassessable" for a in assessments)
    if unassessable * 2 >= len(assessments):
        return "Low"
    if compared * 5 >= len(assessments) * 3 and not any(a.failed_receipts for a in assessments):
        return "High"
    return "Medium"


def cap_confidence(proposed: str | None, cap: Confidence) -> Confidence:
    if proposed not in CONFIDENCE_ORDER:
        return cap
    return proposed if CONFIDENCE_ORDER.index(proposed) <= CONFIDENCE_ORDER.index(cap) else cap  # type: ignore[return-value]
