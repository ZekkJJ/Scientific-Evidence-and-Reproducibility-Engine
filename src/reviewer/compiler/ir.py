"""Scientific Intermediate Representation (SIR).

A SIRTestSpec says exactly how to recompute one reported number: which cells, which cohort,
which estimator. It is BLIND: it never carries the paper's reported value, so the executor
cannot grade itself. Only execution/comparator.py ever sees the reported value.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Keys that would leak the expected answer into the executor. Checked recursively.
LEAKY_KEYS = frozenset(
    {
        "expected",
        "expected_value",
        "expected_result",
        "reported",
        "reported_value",
        "target",
        "target_value",
        "answer",
        "ground_truth",
        "paper_value",
    }
)


def find_leaky_keys(obj: Any, path: str = "") -> list[str]:
    """Return dotted paths of any key in LEAKY_KEYS inside nested dicts/lists."""
    hits: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}" if path else str(key)
            if str(key).strip().lower() in LEAKY_KEYS:
                hits.append(here)
            hits.extend(find_leaky_keys(value, here))
    elif isinstance(obj, (list, tuple)):
        for i, value in enumerate(obj):
            hits.extend(find_leaky_keys(value, f"{path}[{i}]"))
    return hits


class SIRTestSpec(BaseModel):
    """One blind recomputation. Contains zero expected/reported values by construction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    test_id: str = Field(description="T001, T002, ...")
    claim_id: int = Field(ge=1)
    operation: str = Field(min_length=1, description="Name of a built-in operator, or 'codegen'")
    input_evidence: list[str] = Field(min_length=1, description="Anchor IDs of the data to compute on")
    method_evidence: list[str] = Field(
        default_factory=list, description="Anchor IDs of the text that defines the method"
    )
    population: dict[str, Any] = Field(default_factory=dict)
    group_by: list[str] = Field(default_factory=list)
    aggregation: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    missing_value_policy: str = "exclude"
    qualifier_policy: Literal["exclude_qualified", "use_reported_limit", "fail_on_qualified"] | None = Field(
        default=None,
        description="How censored cells ('*715.308' below LOD, '**' above, footnoted) are treated; "
        "required whenever the test reads numeric table values",
    )
    unit: str | None = None
    description: str = Field(default="", description="One plain sentence: what is recomputed and how")
    assumptions: list[str] = Field(default_factory=list)
    alternative_to: str | None = Field(
        default=None, description="test_id of the primary test when this test is an alternative interpretation"
    )
    execution_budget_seconds: int = Field(default=30, ge=1, le=300)

    @field_validator("test_id")
    @classmethod
    def _test_id_format(cls, v: str) -> str:
        if not re.fullmatch(r"T\d{3,}", v):
            raise ValueError("test_id must look like T001")
        return v

    @model_validator(mode="after")
    def _no_target_leakage(self) -> "SIRTestSpec":
        hits = find_leaky_keys(self.population, "population") + find_leaky_keys(self.parameters, "parameters")
        if hits:
            raise ValueError(f"target leakage: spec carries expected/reported values at {hits}")
        return self
