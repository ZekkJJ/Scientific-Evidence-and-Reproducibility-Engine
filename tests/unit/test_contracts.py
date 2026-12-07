from __future__ import annotations

import pytest
from pydantic import ValidationError

from reviewer.adjudication.models import (
    Assertion,
    ClaimItem,
    ClaimVerdict,
    CollectionSummary,
    DataCodeCheck,
    PaperDossier,
    Recommendation,
    ReportingGaps,
)
from reviewer.compiler.ir import SIRTestSpec, find_leaky_keys
from reviewer.evidence.models import (
    EvidenceAnchor,
    PaperEvidenceIndex,
    QualifiedCell,
    cell_anchor_id,
    cell_ref,
    column_letter,
    line_anchor_id,
    pdf_anchor_id,
)
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt

SHA = "a" * 64
PID = "03_Some_Paper"


# ---------- anchors ----------

@pytest.mark.parametrize("idx,letters", [(0, "A"), (25, "Z"), (26, "AA"), (51, "AZ"), (701, "ZZ"), (702, "AAA")])
def test_column_letter(idx, letters):
    assert column_letter(idx) == letters


def test_cell_ref_is_one_based_rows():
    assert cell_ref(0, 0) == "A1"
    assert cell_ref(2, 26) == "AA3"


def test_anchor_id_builders():
    assert pdf_anchor_id(PID, "paper.pdf", 4) == f"{PID}:paper.pdf:p4"
    assert pdf_anchor_id(PID, "supplements/x.pdf", 1, 2) == f"{PID}:supplements/x.pdf:p1:b02"
    assert cell_anchor_id(PID, "data/t.xlsx", "Table S6", "E5") == f"{PID}:data/t.xlsx:Table S6!E5"
    assert cell_anchor_id(PID, "data/t.xlsx", "Ex", "Y2", "Z3") == f"{PID}:data/t.xlsx:Ex!Y2:Z3"
    assert line_anchor_id(PID, "data/t.csv", 2) == f"{PID}:data/t.csv:L2"
    assert line_anchor_id(PID, "data/t.csv", 2, 4) == f"{PID}:data/t.csv:L2-L4"
    with pytest.raises(ValueError):
        pdf_anchor_id(PID, "paper.pdf", 0)
    with pytest.raises(ValueError):
        cell_anchor_id(PID, "data/t.xlsx", "S6", "e5")


def _anchor(**kw) -> EvidenceAnchor:
    base = dict(
        anchor_id=f"{PID}:paper.pdf:p4",
        paper_id=PID,
        source_path="paper.pdf",
        source_type="pdf_text",
        location={"page": 4},
        content_excerpt="E4 0.52",
        sha256=SHA,
    )
    base.update(kw)
    return EvidenceAnchor(**base)


def test_anchor_valid():
    assert _anchor().anchor_id.endswith(":p4")


@pytest.mark.parametrize(
    "override",
    [
        {"anchor_id": "OTHER:paper.pdf:p4"},
        {"source_path": "data\\x.csv", "anchor_id": f"{PID}:data\\x.csv:L1"},
        {"source_path": "../escape.pdf", "anchor_id": f"{PID}:../escape.pdf:p1"},
        {"sha256": "XYZ"},
        {"source_type": "webpage"},
    ],
)
def test_anchor_rejects_bad_fields(override):
    with pytest.raises(ValidationError):
        _anchor(**override)


def test_anchor_is_frozen():
    a = _anchor()
    with pytest.raises(ValidationError):
        a.content_excerpt = "changed"


def test_qualified_cell():
    q = QualifiedCell(
        source_cell="Table S6!E5",
        original_value="*715.308",
        numeric_value=715.308,
        qualifier="below_detection_limit",
        qualifier_source="Table S6!A1822",
    )
    assert q.numeric_value == 715.308
    QualifiedCell(source_cell="Table S6!E9", original_value="NA", qualifier="not_available")
    with pytest.raises(ValidationError):
        QualifiedCell(source_cell="Table S6!E9", original_value="NA", qualifier="exact")
    with pytest.raises(ValidationError):
        QualifiedCell(source_cell="E5", original_value="1", numeric_value=1.0)


def test_index_rejects_duplicates_and_foreign_anchors():
    a = _anchor()
    idx = PaperEvidenceIndex(paper_id=PID, anchors=[a])
    assert idx.has(a.anchor_id) and not idx.has("nope")
    with pytest.raises(ValidationError):
        PaperEvidenceIndex(paper_id=PID, anchors=[a, a])
    with pytest.raises(ValidationError):
        PaperEvidenceIndex(paper_id="other", anchors=[a])


# ---------- SIR ----------

def _spec(**kw) -> SIRTestSpec:
    base = dict(
        test_id="T001",
        claim_id=1,
        operation="binomial_se",
        input_evidence=[f"{PID}:data/t.csv:L2"],
        method_evidence=[f"{PID}:paper.pdf:p2"],
        parameters={"p_column": "freq", "n_column": "chromosomes"},
    )
    base.update(kw)
    return SIRTestSpec(**base)


def test_sir_valid():
    assert _spec().execution_budget_seconds == 30


def test_sir_rejects_expected_value_field():
    with pytest.raises(ValidationError):
        _spec(expected_value=0.06)


def test_sir_rejects_nested_leakage():
    with pytest.raises(ValidationError, match="target leakage"):
        _spec(parameters={"inputs": [{"col": "freq", "Reported_Value": 0.06}]})


def test_find_leaky_keys_paths():
    assert find_leaky_keys({"a": {"answer": 1}, "b": [{"target": 2}]}) == ["a.answer", "b[0].target"]


@pytest.mark.parametrize("bad", ["1", "T1", "test1", "T01a"])
def test_sir_test_id_format(bad):
    with pytest.raises(ValidationError):
        _spec(test_id=bad)


def test_sir_needs_inputs():
    with pytest.raises(ValidationError):
        _spec(input_evidence=[])


# ---------- receipts ----------

def _receipt(**kw) -> ExecutionReceipt:
    base = dict(
        run_id="R1",
        test_id="T001",
        claim_id=1,
        lane="builtin_operator",
        input_anchors=[f"{PID}:data/t.csv:L2"],
        code_hash=SHA,
        status="ok",
        computed_value=0.0645,
        duration_ms=3,
    )
    base.update(kw)
    return ExecutionReceipt(**base)


def test_receipt_rules():
    _receipt()
    _receipt(status="runtime_error", computed_value=None, stderr="boom")
    _receipt(lane="disabled", status="cannot_run", reason="isolation_unavailable", computed_value=None)
    with pytest.raises(ValidationError):
        _receipt(computed_value=None)
    with pytest.raises(ValidationError):
        _receipt(status="timeout")
    with pytest.raises(ValidationError):
        _receipt(lane="disabled", status="runtime_error", computed_value=None)
    with pytest.raises(ValidationError):
        _receipt(lane="disabled", status="cannot_run", computed_value=None)  # no reason


def test_comparison_result():
    c = ComparisonResult(
        test_id="T001",
        claim_id=1,
        receipt_run_id="R1",
        reported_value=0.06,
        reported_anchor=f"{PID}:paper.pdf:p2",
        recomputed_value=0.0645,
        match_status="tolerance_match",
        delta=0.0045,
    )
    assert c.match_status == "tolerance_match"
    with pytest.raises(ValidationError):
        ComparisonResult(
            test_id="T001", claim_id=1, receipt_run_id="R1", reported_value=1,
            reported_anchor="x", match_status="Supported",
        )


# ---------- dossier ----------

def _assertion(i: int = 1) -> Assertion:
    return Assertion(
        assertion_id=f"A{i}", text="E4 frequency is 0.52 in FAD.", evidence_ids=[f"{PID}:paper.pdf:p4"],
        evidence_role="direct_measurement",
    )


def _dossier(summary: str = "A short summary.", n_claims: int = 2, verdict_ids=None) -> PaperDossier:
    claims = [ClaimItem(claim_id=i, statement=f"claim {i}", evidence_ids=[f"{PID}:paper.pdf:p1"]) for i in range(1, n_claims + 1)]
    verdict_ids = verdict_ids or list(range(1, n_claims + 1))
    verdicts = [ClaimVerdict(claim_id=i, verdict="Verified", verification_scope="summary_arithmetic", rationale="ok", assertions=[_assertion(i)]) for i in verdict_ids]
    return PaperDossier(
        paper_id=PID,
        summary=summary,
        main_claims=claims,
        evidence_check=verdicts,
        data_and_code_check=DataCodeCheck(verified=[_assertion(10)]),
        reporting_gaps=ReportingGaps(missing_information=[_assertion(11)]),
        questions_for_authors=["Why?"],
        recommendation=Recommendation(decision="Minor revision", confidence="Medium", justification="Summary data only."),
    )


def test_dossier_valid_and_iter_assertions():
    d = _dossier()
    assert len(list(d.iter_assertions())) == 4


def test_summary_word_limit():
    _dossier(summary=" ".join(["word"] * 150))
    with pytest.raises(ValidationError, match="151 words"):
        _dossier(summary=" ".join(["word"] * 151))


def test_claims_must_be_numbered_and_each_get_a_verdict():
    with pytest.raises(ValidationError):
        _dossier(verdict_ids=[1])
    with pytest.raises(ValidationError):
        _dossier(verdict_ids=[1, 3])


def test_verdict_enum_is_closed():
    with pytest.raises(ValidationError):
        ClaimVerdict(claim_id=1, verdict="Likely true", verification_scope="summary_arithmetic", rationale="x")


def test_unassessable_scope_forces_cannot_be_assessed():
    ClaimVerdict(claim_id=1, verdict="Cannot be assessed", verification_scope="unassessable", rationale="no data")
    ClaimVerdict(claim_id=1, verdict="Verified", verification_scope="summary_arithmetic", rationale="sums check out")
    with pytest.raises(ValidationError):
        ClaimVerdict(claim_id=1, verdict="Verified", verification_scope="unassessable", rationale="x")


def test_assertion_needs_evidence():
    with pytest.raises(ValidationError):
        Assertion(assertion_id="A1", text="x", evidence_ids=[], evidence_role="direct_measurement")


def test_json_schemas_generate_for_structured_output():
    for model in (PaperDossier, CollectionSummary, SIRTestSpec):
        schema = model.model_json_schema()
        assert schema["type"] == "object"


def test_dossier_json_round_trip():
    d = _dossier()
    assert PaperDossier.model_validate_json(d.model_dump_json()) == d
