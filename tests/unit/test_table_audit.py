"""Printed count (percent) cells checked against their table column (execution/table_audit.py): a misprint such as
'17 (80.0)' in a column whose other rows imply about 2,100 people is found; rows with their own denominator, mean (SD)
rows and columns without a shared denominator are left alone. The finding is a receipt the dossier cites."""

from __future__ import annotations

from reviewer.adjudication.facts import FactBook, documented_problems
from reviewer.compiler.claims import CompiledPaper
from reviewer.execution.receipts import ExecutionReceipt
from reviewer.execution.run import PaperExecution
from reviewer.execution.table_audit import audit_page
from reviewer.linker.citations import LinkContext, check_assertion
from tests.m4_helpers import synthetic_store
from tests.synthetic_store import P1, PID

TABLE = """Table 2. Genotype frequencies
1716 (80.9) 206 (80.8) 379 (17.9) 44 (17.3) 0.48
129 (6.1) 15 (5.9) 788 (37.3) 102 (40.0) 0.57
17 (80.0) 2 (0.8) 372 (17.6) 36 (14.1) 0.12
971 (46.1) 103 (40.4) 896 (42.5) 120 (47.1) 0.054
21 (1.0) 5 (2.0) 411 (19.5) 38 (14.9) 0.43
161 (7.6) 11 (4.3) 802 (37.8) 103 (40.4) 0.32
"""


def test_a_count_whose_percentage_its_column_cannot_give_is_found():
    (f,) = audit_page(TABLE)
    assert f["printed"] == "17 (80.0)" and f["column"] == 1 and f["implied_denominator"] == 21
    assert 2050 < f["column_denominator"] < 2200 and f["percent_of_column_denominator"] == 0.8
    assert f["row"].startswith("17 (80.0) 2 (0.8)") and f["examples"] == ["1716 (80.9)", "129 (6.1)"]


def test_rows_with_their_own_denominator_and_columns_without_one_are_left_alone():
    fixed = TABLE.replace("17 (80.0)", "17 (0.8)")
    assert audit_page(fixed) == []
    # a subgroup row: every cell has its own denominator, so no cell is singled out
    assert audit_page(fixed + "15 (50.0) 3 (50.0) 12 (50.0) 2 (50.0) 0.9\n") == []
    # a mean (SD) row printed like a count and percentage: off in every column, so not a misprint
    assert audit_page(fixed + "52 (11) 50 (12) 49 (10) 51 (11) 0.3\n") == []
    # event rates by subgroup: the rows do not share a denominator, so nothing is judged
    rates = "\n".join(f"{k} ({p}) {k2} ({p2})" for k, p, k2, p2 in
                      [(5, "50.0", 9, "30.0"), (40, "10.0", 3, "75.0"), (12, "60.0", 8, "4.0"), (7, "70.0", 30, "15.0"),
                       (2, "1.0", 6, "60.0"), (90, "45.0", 1, "0.5")])
    assert audit_page(rates) == []
    assert audit_page("A sentence with 12 (40.0) and 3 (10.0) once.\n") == []  # too few rows to define a column


def test_the_finding_is_a_cited_receipt_that_passes_the_citation_check(tmp_path):
    store = synthetic_store(tmp_path)
    receipt = ExecutionReceipt(
        run_id=f"R-{PID}-AUDIT1-abc", test_id="AUDIT1", lane="builtin_operator", input_anchors=[P1], code_hash="h",
        status="ok", duration_ms=0,
        computed_value={"printed": "17 (80.0)", "count": 17, "percent": 80.0, "implied_denominator": 21,
                        "column_denominator": 2117, "other_rows": 17, "column": 1, "percent_of_column_denominator": 0.8},
        computed_metadata={"operation": "count_percent_column_audit", "page": 1, "source": "paper.pdf",
                           "row": "In total 6 of 10 treated patients responded.", "examples": ["1716 (80.9)", "129 (6.1)"]})
    execution = PaperExecution(PID, audit_receipts=[receipt])
    assert PaperExecution.from_json(execution.to_json()).audit_receipts == [receipt]
    ctx = LinkContext.for_papers(store, [PID], [execution])
    (p,) = documented_problems(FactBook(CompiledPaper(paper_id=PID), execution, [], check=lambda a: check_assertion(a, ctx)), [])
    assert p.evidence_ids == [receipt.run_id, P1] and p.evidence_role == "computed_receipt"
    assert "'17 (80.0)'" in p.text and "2,117" in p.text and "0.8%" in p.text and check_assertion(p, ctx) == []
