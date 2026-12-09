"""Execution and comparison contracts.

ExecutionReceipt: what the blind executor computed, from which inputs, with which code.
ComparisonResult: the trusted comparator's judgement of computed vs reported. Never a verdict.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Lane = Literal["builtin_operator", "checked_code", "docker_sandbox", "disabled"]
ExecStatus = Literal["ok", "runtime_error", "timeout", "missing_data", "missing_dependency", "cannot_run"]
MatchStatus = Literal[
    "exact_match",
    "tolerance_match",
    "compatible_under_assumption",
    "mismatch",
    "direction_reversed",
    "unassessable",
]


class ExecutionReceipt(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(min_length=1)
    test_id: str
    claim_id: int | None = Field(default=None, ge=1, description="None for receipts not tied to a claim (supplied code)")
    lane: Lane
    input_anchors: list[str] = Field(default_factory=list)
    code_hash: str = Field(description="SHA-256 of the operator source or generated code")
    status: ExecStatus
    computed_value: Any = None
    computed_metadata: dict[str, Any] = Field(default_factory=dict)
    stderr: str | None = None
    reason: str | None = Field(default=None, description="Why it could not run, e.g. 'isolation_unavailable'")
    duration_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _status_consistent(self) -> "ExecutionReceipt":
        if self.status == "ok" and self.computed_value is None:
            raise ValueError("status 'ok' needs a computed_value")
        if self.status != "ok" and self.computed_value is not None:
            raise ValueError("only status 'ok' may carry a computed_value")
        if self.lane == "disabled" and self.status != "cannot_run":
            raise ValueError("lane 'disabled' must report status 'cannot_run'")
        if self.status == "cannot_run" and not self.reason:
            raise ValueError("status 'cannot_run' needs a reason")
        return self


Scale = Literal["proportion", "percent", "count", "raw"]
Relation = Literal["=", "~", "<", "<=", ">", ">="]


class ReportedColumn(BaseModel):
    """A whole reported column (e.g. a fold-change column) checked row by row against a computed vector."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    table: str = Field(description="Table anchor holding the reported column")
    column: str = Field(description="Column reference: header, 'group / header', or letter")


class ReportedValue(BaseModel):
    """A number as the paper prints it. Seen only by the comparator, never by the executor."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_id: int = Field(ge=1)
    test_id: str | None = Field(default=None, description="The SIR test that recomputes this value")
    text: str = Field(min_length=1, description="Exactly as printed, e.g. '73%', '4.6 x 10-5', '±0.06'")
    value: float | None = Field(default=None, description="Numeric value in the printed unit (73 for '73%')")
    unit: Scale = "raw"
    relation: Relation = "="
    anchor: str = Field(description="Where the value is printed")
    group: str | None = Field(default=None, description="Group label when the test returns one value per group")
    role: Literal["claimed", "corrected", "original"] = "claimed"
    column: ReportedColumn | None = None

    @model_validator(mode="after")
    def _value_or_column(self) -> "ReportedValue":
        if (self.value is None) == (self.column is None):
            raise ValueError("give a numeric value or a reported column, not both")
        return self


class ComparisonResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    test_id: str
    claim_id: int = Field(ge=1)
    receipt_run_id: str
    reported_value: Any
    reported_anchor: str
    recomputed_value: Any = None
    match_status: MatchStatus
    delta: float | None = None
    notes: str = ""


RecheckOutcome = Literal["method_correct", "revise_sir", "schema_insufficient"]
Procedure = Literal["stated", "cited_only", "unstated"]


class RecheckResult(BaseModel):
    """A blind audit of one failed test, made without seeing the printed value it failed against.

    method_correct: the test follows the paper's method, so its failed comparison stands.
    revise_sir: the test misread the method or the data; one corrected blind test was run in its place.
    schema_insufficient: the supplied files cannot support a faithful recomputation.
    Any outcome other than method_correct withdraws the original comparison from the verdict: a test that
    misread the paper is not evidence against it. Both receipts stay in the record.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    test_id: str
    claim_id: int = Field(ge=1)
    outcome: RecheckOutcome
    defect: str = Field(default="", description="The concrete defect named by the re-check (empty for method_correct)")
    reason: str = ""
    original_run_id: str
    revised_test_id: str | None = None
    revised_run_id: str | None = None
    revision_errors: list[str] = Field(default_factory=list, description="Why the corrected test was rejected or did not run")
    procedure: Procedure = Field(default="stated", description=(
        "Whether the paper itself establishes how the printed value is computed: stated (a formula, a named test with "
        "its variant, code, or a descriptive definition), cited_only (named only by reference to another publication) "
        "or unstated"))
    procedure_quote: str = Field(default="", description="The paper's sentence that states or cites the procedure, verified verbatim")

    @property
    def withdrawn(self) -> bool:
        return self.outcome != "method_correct"

    @property
    def replaced(self) -> bool:
        """A corrected test ran and produced a receipt."""
        return self.outcome == "revise_sir" and self.revised_run_id is not None and not self.revision_errors
