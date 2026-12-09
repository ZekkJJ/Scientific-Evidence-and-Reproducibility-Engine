"""Claim and compiled-paper models.

The LLM's raw reply is parsed into lenient `Draft*` models; everything that survives deterministic
checks is stored in strict models (`CompiledClaim`, `ReportedValue`, `SIRTestSpec`) inside a
`CompiledPaper`, which is what Pass 3 and Pass 4 consume. Reported values live here, apart from
the tests, so the executor never receives them.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from reviewer.compiler.ir import SIRTestSpec
from reviewer.execution.receipts import ReportedValue


class DraftReportedValue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text: str
    value: float | None = None
    unit: str = "raw"
    relation: str = "="
    anchor: str
    group: str | None = None
    role: str = "claimed"
    test_id: str | None = None
    column: dict[str, Any] | None = None


class DraftClaim(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: int
    statement: str
    quote: str = ""
    anchor: str = ""
    testable: bool = False
    not_testable_reason: str | None = None
    reported_values: list[DraftReportedValue] = Field(default_factory=list)


class DraftErratum(BaseModel):
    model_config = ConfigDict(extra="ignore")

    description: str = ""
    quote: str = ""
    anchor: str = ""
    original_text: str | None = None
    corrected_text: str | None = None
    corrected_anchor: str | None = None
    claim_id: int | None = None
    test_id: str | None = None


class DraftQuote(BaseModel):
    model_config = ConfigDict(extra="ignore")

    quote: str = ""
    anchor: str = ""

    @field_validator("quote", "anchor", mode="before")
    @classmethod
    def _text(cls, v: Any) -> str:
        return v if isinstance(v, str) else ""


class DraftConcern(BaseModel):
    model_config = ConfigDict(extra="ignore")

    kind: str = "methods"
    description: str = ""
    quote: str = ""
    anchor: str = ""
    more: list[DraftQuote] = Field(default_factory=list)  # further places the problem involves
    claim_id: int | None = None

    @field_validator("more", mode="before")
    @classmethod
    def _places(cls, v: Any) -> list[Any]:
        """An optional field: null, a bare string or a malformed entry must not cost the whole compile draft."""
        if not isinstance(v, list):
            return []
        return [x if isinstance(x, dict) else {"quote": x} for x in v if isinstance(x, (dict, str))]


class CompilerDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = ""
    claims: list[DraftClaim] = Field(default_factory=list)
    tests: list[dict[str, Any]] = Field(default_factory=list)
    errata: list[DraftErratum] = Field(default_factory=list)
    concerns: list[DraftConcern] = Field(default_factory=list)


class CoverageBinding(BaseModel):
    model_config = ConfigDict(extra="ignore")

    value_id: int
    test_id: str


class CoverageDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tests: list[dict[str, Any]] = Field(default_factory=list)
    bindings: list[CoverageBinding] = Field(default_factory=list)


class RepairDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tests: list[dict[str, Any]] = Field(default_factory=list)
    dropped: list[dict[str, Any]] = Field(default_factory=list)


class CompiledClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: int = Field(ge=1)
    statement: str
    quote: str
    anchor: str
    quote_verified: bool
    testable: bool
    not_testable_reason: str | None = None


class RejectedTest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    test_id: str
    claim_id: int | None = None
    raw: dict[str, Any]
    errors: list[str]


class DroppedValue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: int
    raw: dict[str, Any]
    errors: list[str]


ConcernKind = Literal["methods", "results", "data", "code", "reporting"]


class ErratumItem(BaseModel):
    """A correction notice found in the supplied materials, with its quote verified at `anchor`."""

    model_config = ConfigDict(extra="forbid")

    erratum_id: str = Field(description="E1, E2, ...")
    description: str
    quote: str
    anchor: str
    original_text: str | None = None
    corrected_text: str | None = None
    corrected_anchor: str | None = Field(default=None, description="Where the corrected value should now appear")
    claim_id: int | None = None
    test_id: str | None = None


class ConcernItem(BaseModel):
    """A problem the compiler spotted while reading (methods, results, data, code, reporting), quote verified."""

    model_config = ConfigDict(extra="forbid")

    concern_id: str = Field(description="C1, C2, ...")
    kind: ConcernKind
    description: str
    quote: str
    anchor: str
    claim_id: int | None = None
    # further verified places the problem involves (two printed totals that disagree, cases vs controls)
    more_quotes: list[str] = Field(default_factory=list)
    more_anchors: list[str] = Field(default_factory=list)


class CompiledPaper(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paper_id: str
    title: str = ""
    claims: list[CompiledClaim] = Field(default_factory=list)
    reported_values: list[ReportedValue] = Field(default_factory=list)
    tests: list[SIRTestSpec] = Field(default_factory=list)
    rejected_tests: list[RejectedTest] = Field(default_factory=list)
    dropped_values: list[DroppedValue] = Field(default_factory=list)
    errata: list[ErratumItem] = Field(default_factory=list)
    concerns: list[ConcernItem] = Field(default_factory=list)
    unread_pages: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    llm_calls: list[dict[str, Any]] = Field(default_factory=list)
    seconds: float = 0.0
