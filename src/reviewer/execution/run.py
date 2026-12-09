"""Pass 3 + Pass 4 for one compiled paper: execute every accepted test blindly, then compare.

The executor receives only `compiled.tests`; reported values are handed to the comparator alone.
Supplied code files get 'cannot_run' receipts (indexed statically; Docker lane deferred).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from reviewer.compiler.claims import CompiledPaper
from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.comparator import compare_bound
from reviewer.execution.executor import execute_paper
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, RecheckResult, ReportedValue
from reviewer.execution.sandbox import supplied_code_receipts
from reviewer.execution.table_audit import audit_printed_tables


@dataclass
class PaperExecution:
    paper_id: str
    receipts: list[ExecutionReceipt] = field(default_factory=list)
    code_receipts: list[ExecutionReceipt] = field(default_factory=list)
    comparisons: list[ComparisonResult] = field(default_factory=list)
    reported: list[ReportedValue] = field(default_factory=list)  # reported[i] is the value comparisons[i] graded
    rechecks: list[RecheckResult] = field(default_factory=list)  # blind audits of failed tests
    revised_tests: list[SIRTestSpec] = field(default_factory=list)  # corrected tests a re-check ran
    threshold_tests: list[SIRTestSpec] = field(default_factory=list)  # tests rerun without an exclusion threshold
    audit_receipts: list[ExecutionReceipt] = field(default_factory=list)  # printed tables checked against themselves

    def pairs(self) -> list[tuple[ReportedValue, ComparisonResult]]:
        return list(zip(self.reported, self.comparisons))

    def recheck(self, test_id: str) -> RecheckResult | None:
        return next((r for r in self.rechecks if r.test_id == test_id), None)

    def withdrawn(self, cmp: ComparisonResult) -> RecheckResult | None:
        """The re-check that withdrew this comparison (its test misread the paper), if any."""
        r = self.recheck(cmp.test_id)
        return r if r is not None and r.withdrawn and r.original_run_id == cmp.receipt_run_id else None

    def all_tests(self, compiled: CompiledPaper) -> list[SIRTestSpec]:
        return list(compiled.tests) + list(self.revised_tests) + list(self.threshold_tests)

    def receipt(self, run_id: str) -> ExecutionReceipt | None:
        return next((r for r in self.receipts + self.code_receipts + self.audit_receipts if r.run_id == run_id), None)

    @classmethod
    def from_json(cls, data: dict) -> "PaperExecution":
        return cls(paper_id=data["paper_id"],
                   receipts=[ExecutionReceipt.model_validate(r) for r in data.get("receipts", [])],
                   code_receipts=[ExecutionReceipt.model_validate(r) for r in data.get("code_receipts", [])],
                   comparisons=[ComparisonResult.model_validate(c) for c in data.get("comparisons", [])],
                   reported=[ReportedValue.model_validate(r) for r in data.get("reported", [])],
                   rechecks=[RecheckResult.model_validate(r) for r in data.get("rechecks", [])],
                   revised_tests=[SIRTestSpec.model_validate(t) for t in data.get("revised_tests", [])],
                   threshold_tests=[SIRTestSpec.model_validate(t) for t in data.get("threshold_tests", [])],
                   audit_receipts=[ExecutionReceipt.model_validate(r) for r in data.get("audit_receipts", [])])

    def to_json(self) -> dict:
        return {"paper_id": self.paper_id,
                "receipts": [r.model_dump(mode="json") for r in self.receipts],
                "code_receipts": [r.model_dump(mode="json") for r in self.code_receipts],
                "comparisons": [c.model_dump(mode="json") for c in self.comparisons],
                "reported": [r.model_dump(mode="json") for r in self.reported],
                "rechecks": [r.model_dump(mode="json") for r in self.rechecks],
                "revised_tests": [t.model_dump(mode="json") for t in self.revised_tests],
                "threshold_tests": [t.model_dump(mode="json") for t in self.threshold_tests],
                "audit_receipts": [r.model_dump(mode="json") for r in self.audit_receipts]}

    def save(self, out_dir: Path) -> None:
        path = out_dir / "execution" / f"{self.paper_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=1, default=str), encoding="utf-8")


THRESHOLD_OPS = (">", ">=", "<", "<=")


def threshold_alternatives(tests: list[SIRTestSpec]) -> list[SIRTestSpec]:
    """For each primary test that drops rows by a numeric threshold, the same test without that threshold.

    Exclusion cut-offs (rates above a limit, ages below one) are where a paper's text, its code and its printed
    numbers most often part ways. The variant is blind like every test; the comparator uses it only when the primary
    fails, and a value that reproduces only without the cut-off is reported as sensitive to it, never as verified
    by the primary. Category filters (==, in) define the group a value is about, so they are kept."""
    out = []
    for t in tests:
        filters = (t.population or {}).get("filters") or []
        cut = [f for f in filters if isinstance(f, dict) and f.get("op") in THRESHOLD_OPS]
        if t.alternative_to is not None or not cut or not t.test_id[1:].isdigit() or len(t.test_id) > 4:
            continue
        kept = [f for f in filters if f not in cut]
        text = " and ".join(f"{f.get('column')} {f.get('op')} {f.get('value')}" for f in cut)
        out.append(t.model_copy(update={
            "test_id": "T8" + t.test_id[1:], "alternative_to": t.test_id,
            "population": {**t.population, "filters": kept},
            "assumptions": [f"without the exclusion threshold {text} (every row that passes the other filters)"],
            "description": f"{t.description} Rerun without the exclusion threshold {text}.".strip()}))
    return out


_RELATIVE = re.compile(r"\(\s*([A-Za-z_]\w*)\s*-\s*([A-Za-z_]\w*)\s*\)\s*/\s*([A-Za-z_]\w*)")


def _other_reference(m: re.Match) -> str:
    a, b, ref = m.group(1), m.group(2), m.group(3)
    if ref == b:
        return f"({a}-{b})/{a}"
    if ref == a:
        return f"({a}-{b})/{b}"
    return m.group(0)


def denominator_alternatives(tests: list[SIRTestSpec]) -> list[SIRTestSpec]:
    """For each primary formula test that computes a relative difference, the same test against the other reference.

    "X underestimates Y by 23%" is (Y-X)/Y for some authors and (Y-X)/X for others, and papers rarely say which.
    The variant divides every (A-B)/B by A instead (and every (A-B)/A by B). Like the threshold variants it is used
    only when the primary fails, and a value that reproduces only this way is reported as sensitive to the choice of
    reference, never as verified by the primary."""
    out = []
    for t in tests:
        expr = t.parameters.get("expression") if t.operation == "formula" and isinstance(t.parameters, dict) else None
        if not isinstance(expr, str) or t.alternative_to is not None or not t.test_id[1:].isdigit() or len(t.test_id) > 4:
            continue
        flipped = _RELATIVE.sub(_other_reference, expr)
        if flipped == expr:
            continue
        out.append(t.model_copy(update={
            "test_id": "T7" + t.test_id[1:], "alternative_to": t.test_id,
            "parameters": {**t.parameters, "expression": flipped},
            "assumptions": ["relative difference taken against the other value (the other reference for the percentage)"],
            "description": f"{t.description} Rerun with each relative difference divided by the other value.".strip()}))
    return out


def execute_and_compare(compiled: CompiledPaper, store: EvidenceStore, out_dir: Path | None = None) -> PaperExecution:
    pid = compiled.paper_id
    result = PaperExecution(pid)
    result.receipts = execute_paper(compiled.tests, store, pid, out_dir / "checkpoints" / pid if out_dir else None)
    index = store.indexes[pid]
    code = [f.source_path for f in index.files if f.kind == "code"]
    result.code_receipts = supplied_code_receipts(pid, Path(index.root_dir), code)
    result.audit_receipts = audit_printed_tables(store, pid)

    taken = {t.test_id for t in compiled.tests}
    variants = threshold_alternatives(compiled.tests) + denominator_alternatives(compiled.tests)
    result.threshold_tests = [t for t in variants if t.test_id not in taken]  # automatic variants of primary tests
    if result.threshold_tests:
        result.receipts += execute_paper(result.threshold_tests, store, pid,
                                         out_dir / "checkpoints" / pid if out_dir else None)
    by_test = {r.test_id: r for r in result.receipts}
    specs = {t.test_id: t for t in compiled.tests}
    alternatives: dict[str, list[tuple[ExecutionReceipt, str]]] = {}
    for t in list(compiled.tests) + result.threshold_tests:
        if t.alternative_to and t.test_id in by_test:
            label = "; ".join(t.assumptions) or f"{t.operation} with aggregation {t.aggregation or 'default'}"
            alternatives.setdefault(t.alternative_to, []).append((by_test[t.test_id], label))
    bound: dict[str, list[ReportedValue]] = {}
    for rv in compiled.reported_values:
        if rv.test_id in by_test and specs[rv.test_id].alternative_to is None:
            bound.setdefault(rv.test_id, []).append(rv)
    claim_text = {c.claim_id: f"{c.statement} {c.quote or ''}" for c in compiled.claims}
    by_claim: dict[int, list[ReportedValue]] = {}
    for rv in compiled.reported_values:
        by_claim.setdefault(rv.claim_id, []).append(rv)
    for tid, values in bound.items():
        cid = specs[tid].claim_id
        result.comparisons.extend(compare_bound(by_test[tid], values, store=store, alternatives=alternatives.get(tid, []),
                                                context=claim_text.get(cid, ""), claim_values=by_claim.get(cid, []),
                                                assumptions=specs[tid].assumptions))
        result.reported.extend(values)
    if out_dir:
        result.save(out_dir)
    return result
