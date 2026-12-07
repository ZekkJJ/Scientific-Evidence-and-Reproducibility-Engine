"""Pass 3 + Pass 4 for one compiled paper: execute every accepted test blindly, then compare.

The executor receives only `compiled.tests`; reported values are handed to the comparator alone.
Supplied code files get 'cannot_run' receipts (indexed statically; Docker lane deferred).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from reviewer.compiler.claims import CompiledPaper
from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.comparator import compare_bound
from reviewer.execution.executor import execute_paper
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, RecheckResult, ReportedValue
from reviewer.execution.sandbox import supplied_code_receipts


@dataclass
class PaperExecution:
    paper_id: str
    receipts: list[ExecutionReceipt] = field(default_factory=list)
    code_receipts: list[ExecutionReceipt] = field(default_factory=list)
    comparisons: list[ComparisonResult] = field(default_factory=list)
    reported: list[ReportedValue] = field(default_factory=list)  # reported[i] is the value comparisons[i] graded
    rechecks: list[RecheckResult] = field(default_factory=list)  # blind audits of failed tests
    revised_tests: list[SIRTestSpec] = field(default_factory=list)  # corrected tests a re-check ran

    def pairs(self) -> list[tuple[ReportedValue, ComparisonResult]]:
        return list(zip(self.reported, self.comparisons))

    def recheck(self, test_id: str) -> RecheckResult | None:
        return next((r for r in self.rechecks if r.test_id == test_id), None)

    def withdrawn(self, cmp: ComparisonResult) -> RecheckResult | None:
        """The re-check that withdrew this comparison (its test misread the paper), if any."""
        r = self.recheck(cmp.test_id)
        return r if r is not None and r.withdrawn and r.original_run_id == cmp.receipt_run_id else None

    def all_tests(self, compiled: CompiledPaper) -> list[SIRTestSpec]:
        return list(compiled.tests) + list(self.revised_tests)

    def receipt(self, run_id: str) -> ExecutionReceipt | None:
        return next((r for r in self.receipts + self.code_receipts if r.run_id == run_id), None)

    @classmethod
    def from_json(cls, data: dict) -> "PaperExecution":
        return cls(paper_id=data["paper_id"],
                   receipts=[ExecutionReceipt.model_validate(r) for r in data.get("receipts", [])],
                   code_receipts=[ExecutionReceipt.model_validate(r) for r in data.get("code_receipts", [])],
                   comparisons=[ComparisonResult.model_validate(c) for c in data.get("comparisons", [])],
                   reported=[ReportedValue.model_validate(r) for r in data.get("reported", [])],
                   rechecks=[RecheckResult.model_validate(r) for r in data.get("rechecks", [])],
                   revised_tests=[SIRTestSpec.model_validate(t) for t in data.get("revised_tests", [])])

    def to_json(self) -> dict:
        return {"paper_id": self.paper_id,
                "receipts": [r.model_dump(mode="json") for r in self.receipts],
                "code_receipts": [r.model_dump(mode="json") for r in self.code_receipts],
                "comparisons": [c.model_dump(mode="json") for c in self.comparisons],
                "reported": [r.model_dump(mode="json") for r in self.reported],
                "rechecks": [r.model_dump(mode="json") for r in self.rechecks],
                "revised_tests": [t.model_dump(mode="json") for t in self.revised_tests]}

    def save(self, out_dir: Path) -> None:
        path = out_dir / "execution" / f"{self.paper_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=1, default=str), encoding="utf-8")


def execute_and_compare(compiled: CompiledPaper, store: EvidenceStore, out_dir: Path | None = None) -> PaperExecution:
    pid = compiled.paper_id
    result = PaperExecution(pid)
    result.receipts = execute_paper(compiled.tests, store, pid, out_dir / "checkpoints" / pid if out_dir else None)
    index = store.indexes[pid]
    code = [f.source_path for f in index.files if f.kind == "code"]
    result.code_receipts = supplied_code_receipts(pid, Path(index.root_dir), code)

    by_test = {r.test_id: r for r in result.receipts}
    specs = {t.test_id: t for t in compiled.tests}
    alternatives: dict[str, list[tuple[ExecutionReceipt, str]]] = {}
    for t in compiled.tests:
        if t.alternative_to and t.test_id in by_test:
            label = "; ".join(t.assumptions) or f"{t.operation} with aggregation {t.aggregation or 'default'}"
            alternatives.setdefault(t.alternative_to, []).append((by_test[t.test_id], label))
    bound: dict[str, list[ReportedValue]] = {}
    for rv in compiled.reported_values:
        if rv.test_id in by_test and specs[rv.test_id].alternative_to is None:
            bound.setdefault(rv.test_id, []).append(rv)
    for tid, values in bound.items():
        result.comparisons.extend(compare_bound(by_test[tid], values, store=store, alternatives=alternatives.get(tid, [])))
        result.reported.extend(values)
    if out_dir:
        result.save(out_dir)
    return result
