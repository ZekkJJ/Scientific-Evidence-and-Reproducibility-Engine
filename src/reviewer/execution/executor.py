"""Pass 3: blind execution of validated SIR tests, one isolated failure domain per test.

Each test gets its own deadline, try/except and checkpoint file, so a crash or hang in T005
never discards T001-T004. The executor sees only SIRTestSpecs (no reported values) and only
writes ExecutionReceipts (no verdicts).
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.operators import OPERATORS, OpContext
from reviewer.execution.receipts import ExecutionReceipt
from reviewer.execution.sandbox import cannot_run_receipt, docker_available
from reviewer.execution.tables import TableError


def spec_hash(spec: SIRTestSpec) -> str:
    return hashlib.sha256(spec.model_dump_json().encode("utf-8")).hexdigest()


def run_id_for(paper_id: str, spec: SIRTestSpec) -> str:
    return f"R-{paper_id}-{spec.test_id}-{spec_hash(spec)[:10]}"


def _jsonable(value: Any) -> Any:
    """Receipts are persisted as JSON: turn numpy scalars and NaN into plain values."""
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


def _run_with_deadline(fn, seconds: float) -> tuple[str, Any]:
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["ok"] = fn()
        except BaseException as exc:  # noqa: BLE001 - reported in the receipt
            box["err"] = exc

    th = threading.Thread(target=target, daemon=True)  # daemon: a hung operator never blocks exit
    th.start()
    th.join(seconds)
    if th.is_alive():
        return "timeout", None
    return ("err", box["err"]) if "err" in box else ("ok", box["ok"])


def execute_spec(spec: SIRTestSpec, store: EvidenceStore, paper_id: str) -> ExecutionReceipt:
    run_id = run_id_for(paper_id, spec)
    op = OPERATORS.get(spec.operation)
    if op is None:
        code_hash = hashlib.sha256(spec.operation.encode()).hexdigest()
        reason = "isolation_unavailable" if not docker_available() else "codegen_deferred"
        return cannot_run_receipt(run_id, spec.test_id, spec.claim_id, list(spec.input_evidence), code_hash, reason,
                                  f"operation {spec.operation!r} is not a built-in operator; arbitrary code runs only in Docker")
    ctx = OpContext(store=store, spec=spec)
    started = time.perf_counter()

    def call():
        return op.fn(ctx, op.params.model_validate(spec.parameters))

    state, payload = _run_with_deadline(call, spec.execution_budget_seconds)
    duration = int((time.perf_counter() - started) * 1000)
    anchors = list(dict.fromkeys(list(spec.input_evidence) + ctx.anchors_used))
    lane = "checked_code" if spec.operation == "python_code" else "builtin_operator"
    base = dict(run_id=run_id, test_id=spec.test_id, claim_id=spec.claim_id, lane=lane,
                input_anchors=anchors, code_hash=op.code_hash, duration_ms=duration)
    meta_common = {"operation": spec.operation, "qualifier_policy": spec.qualifier_policy, "qualifier_counts": _jsonable(ctx.qualifier_counts)}
    if state == "timeout":
        return ExecutionReceipt(**base, status="timeout", stderr=f"exceeded {spec.execution_budget_seconds}s budget", computed_metadata=meta_common)
    if state == "err":
        exc = payload
        if isinstance(exc, (TableError, ValidationError, KeyError, ValueError)):
            status = "missing_data" if isinstance(exc, TableError) else "runtime_error"
        elif isinstance(exc, ImportError):
            status = "missing_dependency"
        else:
            status = "runtime_error"
        return ExecutionReceipt(**base, status=status, stderr=f"{type(exc).__name__}: {exc}"[:2000], computed_metadata=meta_common)
    result = payload
    value = _jsonable(result.value)
    if value is None:
        return ExecutionReceipt(**base, status="missing_data", stderr="operator produced no value", computed_metadata=meta_common)
    meta = {**meta_common, "scale": result.scale, **_jsonable(result.metadata)}
    report = getattr(op.params.model_validate(spec.parameters), "report", None)
    if isinstance(report, str):
        meta.setdefault("report", report)  # what the value is (a rate, a statistic, a p-value), for the comparator
    return ExecutionReceipt(**base, status="ok", computed_value=value, computed_metadata=meta)


def execute_paper(specs: list[SIRTestSpec], store: EvidenceStore, paper_id: str,
                  checkpoint_dir: Path | None = None) -> list[ExecutionReceipt]:
    """Run every test; reuse a checkpointed receipt when spec and operator code are unchanged."""
    receipts = []
    if checkpoint_dir:
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
    for spec in specs:
        ckpt = checkpoint_dir / f"{spec.test_id}.json" if checkpoint_dir else None
        op = OPERATORS.get(spec.operation)
        key = {"spec_hash": spec_hash(spec), "code_hash": op.code_hash if op else None}
        if ckpt and ckpt.exists():
            try:
                saved = json.loads(ckpt.read_text(encoding="utf-8"))
                if saved.get("key") == key:
                    receipts.append(ExecutionReceipt.model_validate(saved["receipt"]))
                    continue
            except (OSError, ValueError, ValidationError):
                pass  # unreadable checkpoint: recompute
        try:
            receipt = execute_spec(spec, store, paper_id)
        except Exception as exc:  # last-resort isolation: one broken test never sinks the others
            receipt = ExecutionReceipt(run_id=run_id_for(paper_id, spec), test_id=spec.test_id, claim_id=spec.claim_id,
                                       lane="builtin_operator", input_anchors=list(spec.input_evidence),
                                       code_hash=key["code_hash"] or "", status="runtime_error",
                                       stderr=f"{type(exc).__name__}: {exc}"[:2000], duration_ms=0)
        if ckpt:
            tmp = ckpt.with_suffix(".tmp")
            tmp.write_text(json.dumps({"key": key, "receipt": receipt.model_dump(mode="json")}), encoding="utf-8")
            tmp.replace(ckpt)
        receipts.append(receipt)
    return receipts
