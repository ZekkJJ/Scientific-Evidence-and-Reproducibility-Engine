"""The HTML report: escapes paper text, marks the quoted passage, opens receipts onto printed vs recomputed values,
loads nothing from the network, and renders the same bytes for the same run."""

from __future__ import annotations

import re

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
from reviewer.evidence.models import EvidenceAnchor, PaperEvidenceIndex, SourceFile
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt
from reviewer.execution.run import PaperExecution
from reviewer.ingestion.cache import RunCache
from reviewer.report_html import highlight, numbers_in, render_report

PID = "html_paper"
PAGE = f"{PID}:paper.pdf:p2"
CELL = f"{PID}:data/t.xlsx:Sheet1!B4"
RUN = f"R-{PID}-T001-abcdef0123"
TEXT = ("Methods. Patients were enrolled at three sites.\nResults. The response rate was 42% (21 of 50) in the "
        "treated group, against 18% in controls <script>alert(1)</script>.")


def _store(tmp_path) -> EvidenceStore:
    anchors = [
        EvidenceAnchor(anchor_id=PAGE, paper_id=PID, source_path="paper.pdf", source_type="pdf_text",
                       location={"page": 2, "page_class": "text", "needs_vision": False}, content_excerpt=TEXT, sha256="a" * 64),
        EvidenceAnchor(anchor_id=CELL, paper_id=PID, source_path="data/t.xlsx", source_type="excel_cell",
                       location={"sheet": "Sheet1", "cell": "B4"}, content_excerpt="21", sha256="b" * 64),
    ]
    files = [SourceFile(source_path="paper.pdf", kind="main_pdf", size_bytes=1, sha256="a" * 64)]
    index = PaperEvidenceIndex(paper_id=PID, root_dir=str(tmp_path), main_pdf="paper.pdf", files=files, anchors=anchors)
    return EvidenceStore({PID: index}, RunCache(tmp_path / ".cache"))


def _execution() -> PaperExecution:
    r = ExecutionReceipt(run_id=RUN, test_id="T001", claim_id=1, lane="builtin_operator", input_anchors=[CELL],
                         code_hash="c" * 64, status="ok", computed_value=0.42,
                         computed_metadata={"operation": "grouped_rate", "scale": "proportion", "k": 21, "n": 50},
                         duration_ms=3)
    c = ComparisonResult(test_id="T001", claim_id=1, receipt_run_id=RUN, reported_value=42, reported_anchor=PAGE,
                         recomputed_value=0.42, match_status="exact_match", delta=0.0, notes="42% = 21/50")
    return PaperExecution(paper_id=PID, receipts=[r], comparisons=[c])


def _dossier() -> PaperDossier:
    quote = "The response rate was 42% (21 of 50) in the treated group"
    return PaperDossier(
        paper_id=PID, title="A <b>trial</b>", summary="One claim was checked.",
        main_claims=[ClaimItem(claim_id=1, statement="Treatment raised the response rate to 42%.", evidence_ids=[PAGE], quote=quote)],
        evidence_check=[ClaimVerdict(
            claim_id=1, verdict="Verified", verification_scope="raw_reproduction",
            rationale="The rate was recomputed from the trial table.", test_ids=["T001"],
            assertions=[Assertion(assertion_id="A1", text="Recomputed 21/50 = 42%, matching the printed 42%.",
                                  evidence_ids=[RUN, PAGE], evidence_role="computed_receipt"),
                        Assertion(assertion_id="A2", text="Controls responded at 18%.", evidence_ids=[PAGE],
                                  evidence_role="direct_measurement")])],
        data_and_code_check=DataCodeCheck(), reporting_gaps=ReportingGaps(),
        recommendation=Recommendation(decision="Minor revision", confidence="Medium", justification="Checked at raw level."))


def test_report_escapes_marks_and_opens_receipts(tmp_path):
    report = {"papers": {PID: {"seconds": 12.3, "estimated_usd": 0.0123, "llm_calls": 3}}, "wall_seconds": 15.0,
              "estimated_usd": 0.0123, "models": {"main": {"provider": "test", "model": "m"}}}
    page = render_report([_dossier()], CollectionSummary(paper_ids=[PID]), report, _store(tmp_path), {PID: _execution()})
    assert page.startswith("<!DOCTYPE html>") and "default-src 'none'" in page
    # untrusted text is escaped everywhere
    assert "<script>alert" not in page and "&lt;script&gt;alert(1)&lt;/script&gt;" in page and "<b>trial" not in page
    # the claim's quote is marked on the cited page; a statement without a quote gets its numbers marked
    assert "<mark>The response rate was 42% (21 of 50) in the treated group</mark>" in page
    assert "<mark>18</mark>" in page
    # the receipt opens onto the test, its input cell, the recomputed value and the printed value it matches
    assert "T001 · grouped_rate = 0.42 (42%)" in page and "data/t.xlsx, sheet Sheet1, cell B4" in page
    assert "matches</span>" in page and "42% = 21/50" in page and "Checks behind this verdict" in page
    assert 'class="badge ok">Verified</span>' in page and "$0.0123" in page and "12 s" in page
    # nothing is fetched: no external URLs in src/href, no stylesheet or script links
    assert not re.search(r'(src|href)="(https?:)?//', page) and "<link" not in page
    # one paper: no collection section; same inputs, same bytes
    assert 'id="collection"' not in page
    assert page == render_report([_dossier()], CollectionSummary(paper_ids=[PID]), report, _store(tmp_path), {PID: _execution()})


def test_highlight_finds_quotes_across_line_breaks_and_falls_back_to_numbers():
    text = "first line of the page\nthe rate was\n42% in total, then 7 more"
    assert "<mark>the rate was\n42% in total</mark>" in highlight(text, "The rate was 42% in total")
    assert highlight(text, "absent quote here", ["42"]).count("<mark>42</mark>") == 1
    assert "<mark>" not in highlight(text, None, ["99"]) and highlight(text, None).startswith("first line")
    assert numbers_in("T005 gave 3.208 vs the printed 3.171 (n=830, 1,234 rows)") == ["3.208", "3.171", "830", "1,234"]
