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
  is peripheral to the claim). This holds even when both readings fail on the same side of the printed value:
  two misreadings of one table can agree (a 3x3 reclassification table read twice, each time missing different
  cells), so the agreement is reported but never counted against the claim;
- a record count (rows or distinct IDs of a supplied table) that differs from a total printed in the text is a
  coverage question, not a contradiction: the file may list only part of the population (for example only the
  records that have the event) or several records per unit. The gap is reported, the value is left unchecked
  and the bounds are the same as above.
- a failed statistic (a test statistic, a p-value, a model estimate) whose procedure the paper only cites or does not
  state, as the blind re-check reports with the paper's verbatim sentence, leaves the claim Cannot be assessed: the
  test's formula is an assumption, so methodological equivalence is not established;
- on observation-level (raw) data, three or more failed estimates of one claim that all differ from their printed
  values by one common factor (at least 1.2x either way) leave the claim Cannot be assessed: one cause, either a
  different definition or unit or one error throughout, which the evidence cannot separate. A near miss is a miss;
- a failed value that the claim's own statement does not print (a descriptive mean in the same table as a claim
  about a significance test, a cell beside the one the claim names) is context, not the claim: the discrepancy
  is reported, but on its own it never makes the claim "Contradicted", and the bounds are the same as above.
  Contradicted needs a failed check of a number the claim itself states.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from reviewer.adjudication.corrections import ErratumResolution
from reviewer.adjudication.models import Confidence, Decision, Verdict, VerificationScope
from reviewer.compiler.claims import CompiledClaim, CompiledPaper
from reviewer.compiler.ir import SIRTestSpec
from reviewer.execution.comparator import CODE_NOTE, CODE_P_NOTE, value_kind
from reviewer.execution.operators import OPERATORS
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, RecheckResult, ReportedValue
from reviewer.execution.run import PaperExecution

MATCH = ("exact_match", "tolerance_match")
CONTRA = ("mismatch", "direction_reversed")
COMPATIBLE = "compatible_under_assumption"
ASSESSABLE = MATCH + CONTRA + (COMPATIBLE,)
ROW_OPERATORS = {"cohort_count", "grouped_rate", "grouped_aggregate", "two_group_test", "correlation", "sign_consistency",
                 "linear_regression", "classification_metrics", "paired_test", "k_group_test", "logistic_regression",
                 "python_code"}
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
    failed_twice: list[Pair] = field(default_factory=list)  # ... unless the original test failed on the same side
    sample_only: bool = False  # the claim states a relationship, but every match only describes the sample
    context_only: bool = False  # the claim states a trend, but every match is a number beside it, not one it states
    coverage: list[Pair] = field(default_factory=list)  # record counts that differ from a printed total: never counted
    outside: list[Pair] = field(default_factory=list)  # failed values the claim's statement does not print: never counted
    systematic: list[Pair] = field(default_factory=list)  # raw-data failures sharing one factor: claim not verified
    assumed: list[Pair] = field(default_factory=list)  # failed statistics whose procedure the paper only cites or omits
    scripted: list[Pair] = field(default_factory=list)  # failed values recomputed only by a model-written script
    unchecked: list[ReportedValue] = field(default_factory=list)  # printed values of the claim no counted check reached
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
    if a.systematic or a.assumed:
        # the claim's own numbers fail by one shared factor, or a statistic fails under a procedure the paper does not
        # fix: neither verified nor contradicted (see _set_aside_raw_gaps and _assumed_procedures)
        return ("Cannot be assessed",), "Cannot be assessed"
    if a.unreplaced or a.unconfirmed or a.coverage or a.outside or a.scripted:
        # a value that could not be recomputed faithfully from the supplied files: that part of the claim is unchecked
        return ("Cannot be assessed", "Verified"), "Cannot be assessed"
    if a.unchecked:
        # matched numbers verify the claim only if they carry it: when printed values of the claim went unchecked, the
        # adjudicator decides whether the checked ones establish its central result; by default the majority decides
        checked = len(a.matches) + len(a.compatible)
        first: Verdict = "Verified" if checked >= len(a.unchecked) else "Cannot be assessed"
        other: Verdict = "Cannot be assessed" if first == "Verified" else "Verified"
        return (first, other), first
    # a value that reproduces only under another reading (compatible_under_assumption) is Verified, with the sensitivity
    # documented as a problem; Contradicted needs a failed check or an active erratum (organizer rule)
    return ("Verified",), "Verified"


INFERENTIAL_OPS = {"binomial_test", "contingency_test", "correlation", "k_group_test", "linear_regression", "paired_test",
                   "two_group_test", "log2_fold_change", "logistic_regression"}


def model_based(spec: SIRTestSpec) -> bool:
    """A multivariable model or a stratified estimate: its value depends on coding choices that papers rarely fix in
    full (reference levels, the form of each covariate, which rows a missing value drops), so a failure to reproduce
    it never establishes methodological equivalence on its own, while a match is strong evidence."""
    p = spec.parameters if isinstance(spec.parameters, dict) else {}
    if spec.operation == "logistic_regression":
        return True
    if spec.operation == "linear_regression":
        return bool(p.get("covariates") or p.get("categorical") or p.get("interactions"))
    return spec.operation == "contingency_test" and p.get("method") == "mantel_haenszel"
_STATISTIC = re.compile(r"(?i)^\s*(?:z|t|f|u|w|h|q|d|r|rho|tau|chi[- ]?squared?|x2|or|hr|rr|beta|"
                        r"[χρτβ])\s*(?:²|2)?\s*(?:\([\d.,\s]*\))?\s*[=<>≤≥]")


_EXCLUSION = re.compile(r"(?i)\b(?:excluding|exclusion of|after (?:removing|omitting|dropping|discarding)|"
                        r"(?:removed|omitted|dropped|discarded|excluded) from)\b")


def exclusion_mixes_sources(spec: SIRTestSpec, claim: CompiledClaim) -> bool:
    """Arithmetic on printed numbers for a claim whose values are counted after an exclusion, with inputs printed in
    different places. One input may cover every unit (a total from a table of all samples) and another only the
    units left after the exclusion, so the recomputed ratio need not be the paper's even when both are copied
    correctly (a count over the samples left after one is excluded, divided by a total over all samples)."""
    if spec.operation != "formula" or not _EXCLUSION.search(claim.statement or ""):
        return False
    variables = (spec.parameters or {}).get("variables") or {}
    anchors = {v.get("anchor") for v in variables.values() if isinstance(v, dict) and v.get("anchor")}
    return len(anchors) >= 2


def inferential(spec: SIRTestSpec, rv: ReportedValue) -> bool:
    """A value that depends on a choice of statistical procedure (a test statistic, a p-value, a model estimate), as
    against a descriptive one whose definition is its procedure (a count, a mean, a minimum, a percentage)."""
    return (spec.operation in INFERENTIAL_OPS or value_kind(rv) == "p_value" or bool(_STATISTIC.match(rv.text or "")))


def _recheck_of(a: ClaimAssessment, test_id: str) -> RecheckResult | None:
    """The re-check that audited `test_id`, or the original test's re-check when `test_id` is its corrected test."""
    return next((r for r in a.rechecks if r.test_id == test_id or r.revised_test_id == test_id), None)


def _assumed_procedures(a: ClaimAssessment, specs: dict[str, SIRTestSpec]) -> None:
    """Failed statistics that cannot be held against the claim because the paper does not fix their procedure.

    A blind re-check that finds a test faithful to the paper's description does not show that the paper used that
    exact procedure. When the paper only cites it ("the Z statistic as outlined by Schellenberg et al.") or does not
    state it, and the value depends on that choice (a test statistic, a p-value, a model estimate), the test's formula
    is an assumption: the failure is reported with that caveat and the claim is not marked Contradicted. Descriptive
    values, and statistics whose procedure the paper states (verified by the re-check's verbatim quote), still count."""
    keep = []
    for rv, cmp in a.contradictions:
        spec = specs.get(cmp.test_id)
        r = _recheck_of(a, cmp.test_id)
        if spec is not None and (exclusion_mixes_sources(spec, a.claim) or (
                inferential(spec, rv) and (model_based(spec) or (r is not None and r.procedure != "stated")))):
            a.assumed.append((rv, cmp))
        else:
            keep.append((rv, cmp))
    a.contradictions = keep


COMMON_SPREAD = 1.05  # ratios within 5% of each other share one factor
MIN_COMMON = 3
MIN_FACTOR = 1.2  # a shared factor this far from 1 (or further) marks a different definition or unit, not a near miss


def _gap(cmp: ComparisonResult) -> tuple[float, float] | None:
    """(recomputed, printed on the computed scale) of a scalar comparison, or None."""
    v = cmp.recomputed_value
    if not isinstance(v, (int, float)) or isinstance(v, bool) or cmp.delta is None:
        return None
    rep = float(v) - float(cmp.delta)
    return (float(v), rep) if rep != 0 else None


def _common_ratio(pairs: list[Pair]) -> float:
    ratios = sorted(g[0] / g[1] for _, cmp in pairs if (g := _gap(cmp)))
    return ratios[len(ratios) // 2] if ratios else float("nan")


def _set_aside_raw_gaps(a: ClaimAssessment, specs: dict[str, SIRTestSpec]) -> None:
    """Several failed raw-data values of one claim that are all off by one common factor.

    Three or more printed estimates that each differ from the recomputation by the same factor (all about 0.65x, or
    all 1000x) share one cause: a different definition or unit of the quantity than the one read from the data, or
    one error applied throughout. The evidence cannot tell which, so the claim is neither verified nor contradicted,
    and the discrepancy is reported with its factor. Nothing else is excused here: a single failed value, values off
    by different amounts, a factor near 1 (a near miss is a miss), p-values and counts all count as failed checks."""
    twice = {id(c) for _, c in a.failed_twice}
    raw = [(rv, cmp, g) for rv, cmp in a.contradictions
           if id(cmp) not in twice and cmp.test_id in specs and operator_level(specs[cmp.test_id]) == "raw"
           and rv.relation in ("=", "~") and value_kind(rv) not in ("p_value", "count") and (g := _gap(cmp))]
    ratios = [v / rep for _, _, (v, rep) in raw]
    if len(raw) < MIN_COMMON or not all(r > 0 for r in ratios) or max(ratios) / min(ratios) > COMMON_SPREAD:
        return
    mid = sorted(ratios)[len(ratios) // 2]
    if 1 / MIN_FACTOR < mid < MIN_FACTOR:
        return
    a.systematic = [(rv, cmp) for rv, cmp, _ in raw]
    moved = {id(c) for _, c in a.systematic}
    a.contradictions = [(rv, cmp) for rv, cmp in a.contradictions if id(cmp) not in moved]


_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_GROUPED = re.compile(r"(?<=\d)[,\u2009\u202f\u00a0 ](?=\d{3}(?!\d))")  # digit grouping: comma, thin or no-break space


def printed_in_claim(rv: ReportedValue, claim: CompiledClaim) -> bool:
    """Does the claim's own statement (or its quote) print this value's number?

    A claim is judged on what it states. Values bound to it from the same table or paragraph (a mean beside a test
    result, a neighbouring cell) give context; they are checked and reported, but a failure there is not a failure
    of the claim. Digit grouping ('2,434', '2 434') and signs are ignored, digits of a label ('H1', 'TD2') are not a
    number, and a value whose text holds no digits counts as printed (nothing to look for). A value printed on another
    page than the claim's verified quote counts only if that quote prints it: a number the compiler folded into its
    paraphrase from elsewhere ('summarised in the Discussion as 40') is a value beside the claim, not one it states."""
    elsewhere = (claim.quote and getattr(claim, "quote_verified", False) and rv.anchor and claim.anchor
                 and rv.anchor != claim.anchor)
    text = _GROUPED.sub("", claim.quote if elsewhere else f"{claim.statement or ''} {claim.quote or ''}")
    nums = _NUMBER.findall(_GROUPED.sub("", rv.text or ""))
    if not nums:
        return True
    return any(re.search(r"(?<![A-Za-z\d.])" + re.escape(n) + r"(?!\d)", text) for n in nums)


def _failed_twice_on_one_side(rv: ReportedValue, cmp: ComparisonResult, pairs: list[Pair],
                              rechecks: list[RecheckResult], specs: dict[str, SIRTestSpec]) -> bool:
    """A corrected test failed, and the test it replaced failed on the same side of the same printed value.

    One failed reading may be the reading's fault, and the re-check that replaced it is itself unchecked. When two
    different readings of the method both land above (or both below) the printed number, the disagreement no
    longer rests on one reading. This holds for checks on printed numbers (summary arithmetic), whose inputs are
    all in view; on raw data both readings can miss the same unseen preprocessing step, so it does not apply."""
    r = next((r for r in rechecks if r.revised_test_id == cmp.test_id and r.outcome == "revise_sir"), None)
    if r is None or rv.relation not in ("=", "~") or not cmp.delta:
        return False
    if any(t not in specs or operator_level(specs[t]) == "raw" for t in (r.test_id, cmp.test_id)):
        return False
    key = _value_key(rv)
    for rv0, c in pairs:
        if c.test_id == r.test_id and _value_key(rv0) == key and c.match_status in CONTRA and c.delta:
            return (c.delta > 0) == (cmp.delta > 0)
    return False


def _value_key(rv: ReportedValue) -> tuple:
    return (rv.text, rv.anchor, rv.value, rv.group, rv.role)


def unbound_numbers(claim: CompiledClaim, printed: list[ReportedValue], inputs: set[float]) -> list[ReportedValue]:
    """Numbers the claim's own statement prints that no reported value of the claim carries: unchecked values too.

    The compiler binds some of a claim's printed numbers to tests and may leave others out ('in 626 patients ... a
    median of 83% and 63%' with only 626 bound). Counting only the bound ones would make a claim look fully checked
    when its central numbers were never compared. Numbers inside names (IDH1, e4, CDKN2A, H1) are not values, nor are
    years; a number used as a printed input of a matched check took part in what it verified."""
    text = _GROUPED.sub("", claim.statement or "")
    carried = {n for rv in printed for n in _NUMBER.findall(_GROUPED.sub("", rv.text or ""))}
    values = {float(rv.value) for rv in printed if rv.value is not None} | inputs
    out, seen = [], set()
    for m in re.finditer(r"(?<![A-Za-z\d.\-])(\d+(?:\.\d+)?)(?![\dA-Za-z])", text):
        n = m.group(1)
        if n in carried or n in seen or float(n) in values or (len(n) == 4 and n.isdigit() and 1800 <= int(n) <= 2100):
            continue
        seen.add(n)
        tail = text[m.end():m.end() + 2]
        shown = n + ("%" if tail.startswith("%") else "")
        out.append(ReportedValue(claim_id=claim.claim_id, text=shown, value=float(n),
                                 unit="percent" if shown.endswith("%") else "raw", anchor=claim.anchor))
    return out


def _literals(params) -> set[float]:
    """Every printed number a test takes as a literal input ({"literal": x, "anchor": ...})."""
    if isinstance(params, dict):
        own = {float(params["literal"])} if isinstance(params.get("literal"), (int, float)) and not isinstance(params.get("literal"), bool) else set()
        return own.union(*(_literals(v) for v in params.values())) if params else own
    if isinstance(params, list):
        return set().union(*(_literals(v) for v in params)) if params else set()
    return set()


def is_record_count_gap(cmp: ComparisonResult, specs: dict[str, SIRTestSpec]) -> bool:
    """A count of a supplied table's records, or a total summed down one of its columns, that misses a printed total.

    Both measure which records the file holds: a file that lists 47 of the 48 individuals sums its per-individual
    nuclei column to less than the paper's total without the total being wrong. A sum of printed numbers (`values`)
    is arithmetic on the paper's own figures and still counts when it fails."""
    spec = specs.get(cmp.test_id)
    if cmp.match_status != "mismatch" or spec is None:
        return False
    if spec.operation in RECORD_COUNTS:
        return True
    params = spec.parameters if isinstance(spec.parameters, dict) else {}
    return spec.operation == "sum_check" and bool(params.get("column")) and not params.get("values")


def assess_claim(claim: CompiledClaim, compiled: CompiledPaper, execution: PaperExecution | None,
                 errata: list[ErratumResolution]) -> ClaimAssessment:
    cid = claim.claim_id
    all_tests = execution.all_tests(compiled) if execution is not None else list(compiled.tests)
    specs = {t.test_id: t for t in all_tests}
    a = ClaimAssessment(claim=claim, scope="unassessable", allowed=(), default="Cannot be assessed")
    variants = {t.test_id for t in execution.threshold_tests} if execution is not None else set()
    a.tests = [t for t in all_tests if t.claim_id == cid and t.test_id not in variants]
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
            if is_record_count_gap(cmp, specs):
                a.coverage.append((rv, cmp))
                continue
            if cmp.match_status == "unassessable" and cmp.notes.startswith(CODE_NOTE):
                a.scripted.append((rv, cmp))  # a discrepancy only a model-written script found: reported, never counted
                continue
            if cmp.match_status in CONTRA and not printed_in_claim(rv, claim):
                a.outside.append((rv, cmp))
                if cmp.test_id in specs:
                    levels.add(operator_level(specs[cmp.test_id]))
                continue
            if cmp.match_status in CONTRA and cmp.test_id in revised:
                if _failed_twice_on_one_side(rv, cmp, pairs, a.rechecks, specs):
                    a.failed_twice.append((rv, cmp))  # reported in the reasons, not counted
                a.unconfirmed.append((rv, cmp))
                continue
            bucket = (a.matches if cmp.match_status in MATCH else a.contradictions if cmp.match_status in CONTRA
                      else a.compatible if cmp.match_status == COMPATIBLE else a.uncompared)
            bucket.append((rv, cmp))
            if cmp.match_status in ASSESSABLE and cmp.test_id in specs:
                levels.add(operator_level(specs[cmp.test_id]))
        a.failed_receipts = [r for r in execution.receipts
                             if r.claim_id == cid and r.status != "ok" and r.test_id not in variants]
        _set_aside_raw_gaps(a, specs)
        _assumed_procedures(a, specs)
    has_code = bool(execution and execution.code_receipts)
    if levels:
        a.scope = "raw_reproduction" if "raw" in levels else "summary_arithmetic"
        a.reasons.append(f"compared {len(a.matches) + len(a.contradictions) + len(a.compatible)} reported value(s) "
                         f"at {'observation' if a.scope == 'raw_reproduction' else 'summary'} level")
    elif claim.testable and (a.tests or a.uncompared or a.scripted or a.failed_receipts or has_code or a.errata):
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
    if a.failed_twice:
        texts = ", ".join(repr(rv.text) for rv, _ in a.failed_twice)
        a.reasons.append(f"{texts}: the original test and the re-check's corrected test (two different readings of the "
                         f"method) both put the recomputed value on the same side of the printed number. Neither reading "
                         f"is confirmed to follow the paper's method, and two misreadings of one table can agree, so the "
                         f"discrepancy is reported as a question for the authors, not as a contradiction")
    if a.unconfirmed:
        a.reasons.append(f"{len(a.unconfirmed)} value(s) failed again under the re-check's corrected test; a second reading "
                         f"that no re-check confirmed does not count against the claim, so they are left unchecked")
    if a.outside:
        texts = ", ".join(repr(rv.text) for rv, _ in a.outside[:6])
        a.reasons.append(f"{texts}: recomputed value(s) that do not match a printed number the claim's own statement does "
                         f"not state; the discrepancy is reported, but a number outside the claim does not by itself "
                         f"count against it, so that part is left unchecked")
    if a.systematic:
        texts = ", ".join(f"{rv.text!r}" for rv, _ in a.systematic[:6])
        a.reasons.append(f"{texts}: the printed values do not follow from the supplied data as read here; every one differs "
                         f"from its recomputation by the same factor (recomputed = about {_common_ratio(a.systematic):.3g} x "
                         f"printed). One shared factor means one cause: either the paper's quantity is defined or scaled "
                         f"differently from the data column read, or one error runs through all of them. The supplied "
                         f"evidence cannot tell which, so the discrepancy is reported and the claim is not verified")
    by_id = {t.test_id: t for t in a.tests}
    for rv, cmp in a.assumed:
        r = _recheck_of(a, cmp.test_id)
        spec = by_id.get(cmp.test_id)
        how = ("the claim's values are counted after an exclusion and the test combines numbers printed in different "
               "places, which may not cover the same units (a total over all units divided into a count over the units "
               "left after the exclusion)" if spec is not None and exclusion_mixes_sources(spec, a.claim)
               else "the value comes from a model whose coding the paper does not fix in full (reference levels, covariate "
               "forms, rows dropped for missing values)" if spec is not None and model_based(spec)
               else f"the paper names its procedure only by reference ({r.procedure_quote!r})" if r and r.procedure == "cited_only"
               else "the paper does not state how it computed this value")
        got = cmp.recomputed_value
        shown = f"{got:.4g}" if isinstance(got, (int, float)) and not isinstance(got, bool) else "a different value"
        a.reasons.append(f"{rv.text!r}: recomputed as {shown} under the test's reading of the method, but {how}, so the "
                         f"test's formula is an assumption and methodological equivalence with the paper's procedure is "
                         f"not established. The discrepancy is reported as a problem, not as a confirmed contradiction")
    for rv, cmp in a.scripted:
        got = cmp.recomputed_value
        shown = f"{got:.4g}" if isinstance(got, (int, float)) and not isinstance(got, bool) else "a different value"
        why = ("whether its statistical test, sidedness (one- or two-sided) and sample match the paper's procedure is not "
               "established" if CODE_P_NOTE in cmp.notes else
               "a script can misread the paper's method in ways no check here catches")
        a.reasons.append(f"{rv.text!r}: a script the compiler wrote recomputed {shown} from the supplied data, but {why}, so "
                         f"the discrepancy is reported as a question for the authors and that part of the claim is left "
                         f"unchecked, not contradicted")
    if a.coverage:
        a.reasons.append(f"{len(a.coverage)} record count(s) or column total(s) of a supplied table differ from the printed "
                         f"total; counting or summing the rows shows which records the file holds (it may list only part of "
                         f"the population), not that the paper's total is wrong, so they are left unchecked")
    confirmed = [r for r in a.rechecks if r.outcome == "method_correct"]
    if confirmed and a.contradictions:
        a.reasons.append("a blind re-check confirmed that the failed test follows the paper's described method")
    if a.compatible:
        a.reasons.append("a reported value is reproduced only under an alternative interpretation (estimator sensitivity)")
    if levels:
        counted = {_value_key(rv) for rv, _ in a.matches + a.contradictions + a.compatible + a.outside + a.systematic
                   + a.assumed + a.scripted}
        # printed inputs of a check that matched (18 and 149 in '12% (18 of 149)') took part in what it verified
        inputs = {x for _, cmp in a.matches + a.compatible if cmp.test_id in specs
                  for x in _literals(specs[cmp.test_id].parameters)}
        printed = [rv for rv in compiled.reported_values if rv.claim_id == cid and rv.role != "original"]
        counted |= {_value_key(rv) for rv in printed if rv.value is not None and float(rv.value) in inputs}
        seen: set[tuple] = set()
        for rv in printed:
            k = _value_key(rv)
            if k not in counted and k not in seen:
                seen.add(k)
                a.unchecked.append(rv)
        a.unchecked += unbound_numbers(claim, printed, inputs)
        if a.unchecked:
            n_checked = len({_value_key(rv) for rv in printed} & counted)
            shown = ", ".join(repr(rv.text) for rv in a.unchecked[:8]) + (" ..." if len(a.unchecked) > 8 else "")
            a.reasons.append(f"{n_checked} of {n_checked + len(a.unchecked)} printed values of this claim were checked; "
                             f"not checked: {shown}. Matching numbers verify the claim only if they carry its central result")
    if a.active_errata:
        a.reasons.append("an erratum affecting this claim is not reflected in the supplied files")
    if not a.contradictions and only_describes_sample(claim.statement, a.matches + a.compatible, specs):
        a.sample_only = True
        a.reasons.append("the claim states a relationship, and the values that matched only describe the sample or the "
                         "design (counts, sample sizes, the range of a variable), so the relationship itself is unchecked")
    if (not a.contradictions and not a.sample_only and specs
            and only_context(claim, a.matches + a.compatible, specs)):
        a.context_only = True
        a.reasons.append("the claim states a trend or a shape, and none of the values that matched is a number the claim "
                         "itself states or a check of the trend: they are values beside the claim, so the trend is unchecked")
    a.allowed, a.default = _bounds(a)
    if a.sample_only or a.context_only:
        a.allowed = tuple(v for v in a.allowed if v != "Verified") or ("Cannot be assessed",)
        a.default = "Cannot be assessed" if a.default == "Verified" else a.default
    return a


_TREND = re.compile(r"(?i)\b(?:trends?|monoton\w*|linear(?:ly)?|peak\w*|maxim\w*|minim\w*|rose|rising|fell|steadily|consistently|progressively|dose[- ]response|gradient)\b")
TREND_OPS = INFERENTIAL_OPS | {"sign_consistency", "python_code"}  # checks that can carry a trend themselves


def _stated(rv: ReportedValue, spec: SIRTestSpec | None, claim: CompiledClaim) -> bool:
    """The claim's statement or quote prints this value, or a printed number the check took as an input."""
    text = _GROUPED.sub("", f"{claim.statement or ''} {claim.quote or ''}")
    nums = set(_NUMBER.findall(_GROUPED.sub("", rv.text or "")))
    if spec is not None:
        nums |= {f"{x:g}" for x in _literals(spec.parameters)}
    return not nums or any(re.search(r"(?<![A-Za-z\d.])" + re.escape(n) + r"(?!\d)", text) for n in nums)


def only_context(claim: CompiledClaim, pairs: list[Pair], specs: dict[str, SIRTestSpec]) -> bool:
    """Whether a claim about a trend or a shape matched only values beside it: no match is a number its statement or
    quote prints (nor a check fed by one), and none is a check that can carry a trend (a test, a regression, a sign
    check, a script).

    The mirror of a failed value outside the claim, which never contradicts it: a mean and an SD checked for 'the
    error rose to a maximum at TD6 and then fell' leave the rise and fall unchecked. Comparisons are left out on
    purpose: when a claim compares two groups, the matched group values are its own quantities even when the
    statement paraphrases them without digits."""
    statement = claim.statement or ""
    if not pairs or not _TREND.search(statement):
        return False
    for rv, cmp in pairs:
        spec = specs.get(cmp.test_id)
        if _stated(rv, spec, claim) or (spec is not None and (spec.operation in TREND_OPS or inferential(spec, rv))):
            return False
    return True


_EFFECT = re.compile(
    r"(?i)\b(?:associat\w*|correlat\w*|significan\w*|predict\w*|increas\w*|decreas\w*|improv\w*|reduc\w*|"
    r"rises?|falls?|goes (?:up|down)|differ\w*|enrich\w*|outperform\w*|effects?|depend\w*|linked)\b")
_COMPARISON = re.compile(r"(?i)\b(?:higher|lower|greater|smaller|larger|fewer|more|less|than|better|worse|compared|versus|vs)\b")
SAMPLE_OPS = {"cohort_count"}
SAMPLE_STATS = {"min", "max", "count", "n", "range"}


def only_describes_sample(statement: str, pairs: list[Pair], specs: dict[str, SIRTestSpec]) -> bool:
    """Whether every matched value only says who or what was studied, while the claim states a relationship.

    A record count, a column total or the smallest or largest value of a variable describes the design: it never
    verifies an association, an effect, a trend or a comparison. A count computed from printed counts (group sizes
    that add up) never verifies an association, an effect or a trend, but may carry a comparison of counts ("more
    deletions than amplifications"), so for those the claim must state an effect, not only a comparison."""
    effect = bool(_EFFECT.search(statement or ""))
    comparison = effect or bool(_COMPARISON.search(statement or ""))
    if not pairs or not comparison:
        return False
    for rv, cmp in pairs:
        spec = specs.get(cmp.test_id)
        p = spec.parameters if spec is not None and isinstance(spec.parameters, dict) else {}
        design = spec is not None and (spec.operation in SAMPLE_OPS
                                       or (spec.operation == "sum_check" and bool(p.get("column")) and not p.get("values"))
                                       or (spec.operation == "grouped_aggregate" and str(p.get("statistic", "")).lower() in SAMPLE_STATS))
        count = value_kind(rv) == "count" or (spec is not None and spec.unit == "count")
        if design:
            continue
        if count and effect:
            continue
        return False
    return True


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
