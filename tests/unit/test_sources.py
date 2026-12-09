"""Reader aids in the Markdown views: plain locations for cited ids and the citation-check sentence."""

from __future__ import annotations

from types import SimpleNamespace

from reviewer.sources import _where_anchor, describe, firewall_sentence


def test_cited_ids_get_plain_locations():
    assert _where_anchor("P:paper.pdf:p3", "paper.pdf") == "paper.pdf, page 3"
    assert _where_anchor("P:paper.pdf:p3:vision", "paper.pdf") == "paper.pdf, page 3 (transcribed from the page image)"
    assert _where_anchor("P:data/t.xlsx:Table S4!B7", "data/t.xlsx") == "data/t.xlsx, sheet Table S4, cell B7"
    assert _where_anchor("P:data/t.csv!C2", "data/t.csv") == "data/t.csv, cell C2"
    assert _where_anchor("P:code/fit.R:L12-L15", "code/fit.R") == "code/fit.R, line 12-15"
    assert _where_anchor("P:code/a.ipynb:cell4", "code/a.ipynb") == "code/a.ipynb, notebook cell 4"
    assert _where_anchor("P:data/x.rda:clinical", "data/x.rda") == "data/x.rda, clinical"
    assert _where_anchor("P:data/t.csv", "data/t.csv") == "data/t.csv"


def test_a_receipt_is_described_by_its_test_inputs_and_comparison():
    r = SimpleNamespace(run_id="R-1", test_id="T001", status="ok", computed_value=0.7047, reason="", stderr="",
                        computed_metadata={"operation": "grouped_rate", "scale": "proportion"},
                        input_anchors=["P:data/t.xlsx:Table S4"])
    c = SimpleNamespace(match_status="tolerance_match", reported_value=70.0)
    page = SimpleNamespace(source_path="data/t.xlsx", source_type="excel_sheet", content_excerpt="")
    ctx = SimpleNamespace(receipts={"R-1": r}, comparisons={"R-1": [c]}, store=SimpleNamespace(resolve=lambda a: page))
    where, what = describe("R-1", ctx)
    assert where == "test T001 (grouped_rate) on data/t.xlsx, sheet Table S4" or where.startswith("test T001 (grouped_rate) on data/t.xlsx")
    assert "matches the printed 70" in what and "70.0" not in what


def test_the_citation_check_sentence_reports_what_was_done():
    fw = {"checked": 60, "deterministic_failures": {"a": ["x"]}, "semantic_failures": {"a": "y", "b": "z"},
          "semantic_status": "ok", "repaired": [], "stripped": {"a": ["x"]}, "replaced": ["claim:2"], "downgraded": []}
    s = firewall_sentence(fw)
    assert s.startswith("**Citation check.** 60 statements") and "entailment check" in s and "2 failed a check" in s
    assert "1 was removed" in s and "1 passage was rewritten" in s
    assert "did not run (skipped_no_llm)" in firewall_sentence({**fw, "semantic_status": "skipped_no_llm"})
    assert firewall_sentence(None) == "" and firewall_sentence({"checked": 0}) == ""


def test_a_quote_is_shown_only_beside_the_page_that_prints_it():
    from reviewer.adjudication.models import Assertion, CollectionSummary
    from reviewer.sources import cited_sources

    pages = {"A:paper.pdf:p1": "APOE e4 frequency was 0.50 in patients.", "B:paper.pdf:p1": "Single-nucleus profiles."}
    store = SimpleNamespace(resolve=lambda e: SimpleNamespace(source_path="paper.pdf", source_type="pdf_text",
                                                              content_excerpt=pages[e]) if e in pages else None)
    ctx = SimpleNamespace(store=store, receipts={}, comparisons={}, receipt_paper={})
    a = Assertion(assertion_id="ST1", evidence_role="direct_measurement", text="Both papers study APOE.", evidence_ids=["A:paper.pdf:p1", "B:paper.pdf:p1"],
                  quote="APOE e4 frequency was 0.50")
    cs = CollectionSummary(paper_ids=["A", "B"], shared_topics=[a])
    rows = {i: (where, what) for i, where, what in cited_sources(cs, ctx)}
    assert rows["A:paper.pdf:p1"] == ("A: paper.pdf, page 1", '"APOE e4 frequency was 0.50"')
    assert rows["B:paper.pdf:p1"] == ("B: paper.pdf, page 1", "")
