"""Dossier and collection-summary contracts.

Every factual statement is an Assertion with evidence IDs, so the citation linker can check
each one. Evidence IDs are EvidenceAnchor IDs or ExecutionReceipt run IDs.
"""

from __future__ import annotations

from typing import Iterator, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SUMMARY_MAX_WORDS = 150

# The rubric labels, confirmed by the competition host on 2026-12-07 (they replace Supported / Partially / Not supported).
Verdict = Literal["Verified", "Contradicted", "Cannot be assessed"]
VerificationScope = Literal["raw_reproduction", "summary_arithmetic", "static_inspection", "unassessable"]
Decision = Literal["Accept", "Minor revision", "Major revision", "Reject"]
Confidence = Literal["High", "Medium", "Low"]
EvidenceRole = Literal[
    "direct_measurement",
    "method_definition",
    "computed_receipt",
    "erratum_notice",
    "absence_of_evidence",
]


def word_count(text: str) -> int:
    return len(text.split())


class Assertion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assertion_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    evidence_role: EvidenceRole
    quote: str | None = Field(default=None, description="Verbatim text from the first cited anchor, checked by the linker")
    # quotes at the further anchors (a problem that involves several places); shown to the semantic check, not written
    more_quotes: list[str] = Field(default_factory=list, exclude=True)


class ClaimItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: int = Field(ge=1)
    statement: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1, description="Where the paper states the claim")
    quote: str | None = Field(default=None, description="Verbatim text of the claim at its anchor")


class ClaimVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: int = Field(ge=1)
    verdict: Verdict
    verification_scope: VerificationScope = Field(
        description="How deeply the claim could be checked; tracked separately from the verdict"
    )
    rationale: str = Field(min_length=1)
    assertions: list[Assertion] = Field(default_factory=list)
    test_ids: list[str] = Field(default_factory=list, description="SIR tests behind this verdict")

    @model_validator(mode="after")
    def _scope_consistent(self) -> "ClaimVerdict":
        if self.verification_scope == "unassessable" and self.verdict != "Cannot be assessed":
            raise ValueError("an 'unassessable' claim must have the verdict 'Cannot be assessed'")
        return self


class DataCodeCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verified: list[Assertion] = Field(default_factory=list)
    failed: list[Assertion] = Field(default_factory=list)
    could_not_be_run: list[Assertion] = Field(default_factory=list)


class ReportingGaps(BaseModel):
    model_config = ConfigDict(extra="forbid")

    documented_problems: list[Assertion] = Field(default_factory=list)
    missing_information: list[Assertion] = Field(default_factory=list)


class Recommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    confidence: Confidence
    justification: str = Field(min_length=1)


class PaperDossier(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paper_id: str = Field(min_length=1)
    title: str = ""
    summary: str = Field(min_length=1)
    main_claims: list[ClaimItem] = Field(min_length=1)
    evidence_check: list[ClaimVerdict]
    data_and_code_check: DataCodeCheck
    reporting_gaps: ReportingGaps
    questions_for_authors: list[str] = Field(default_factory=list)
    recommendation: Recommendation
    degraded: bool = Field(default=False, description="True when produced by the fallback path")

    @field_validator("summary")
    @classmethod
    def _summary_length(cls, v: str) -> str:
        n = word_count(v)
        if n > SUMMARY_MAX_WORDS:
            raise ValueError(f"summary has {n} words; the limit is {SUMMARY_MAX_WORDS}")
        return v

    @model_validator(mode="after")
    def _claims_line_up(self) -> "PaperDossier":
        ids = [c.claim_id for c in self.main_claims]
        if ids != list(range(1, len(ids) + 1)):
            raise ValueError(f"main_claims must be numbered 1..N in order, got {ids}")
        verdict_ids = sorted(v.claim_id for v in self.evidence_check)
        if verdict_ids != ids:
            raise ValueError(f"evidence_check must have exactly one verdict per claim; claims {ids}, verdicts {verdict_ids}")
        return self

    def iter_assertions(self) -> Iterator[Assertion]:
        for verdict in self.evidence_check:
            yield from verdict.assertions
        yield from self.data_and_code_check.verified
        yield from self.data_and_code_check.failed
        yield from self.data_and_code_check.could_not_be_run
        yield from self.reporting_gaps.documented_problems
        yield from self.reporting_gaps.missing_information


class CollectionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paper_ids: list[str] = Field(min_length=1)
    conflicting_findings: list[Assertion] = Field(default_factory=list)
    shared_data: list[Assertion] = Field(default_factory=list, description="Studies that share a dataset or cohort")
    shared_topics: list[Assertion] = Field(default_factory=list, description="Related topics, no shared data")
    further_evidence_needed: list[Assertion] = Field(default_factory=list)

    def iter_assertions(self) -> Iterator[Assertion]:
        yield from self.conflicting_findings
        yield from self.shared_data
        yield from self.shared_topics
        yield from self.further_evidence_needed
