"""Milestone 2 regression on the starter collection. Values here are test oracles only."""

from __future__ import annotations

import pytest

from reviewer.evidence.models import cell_anchor_id, line_anchor_id, object_anchor_id, pdf_anchor_id
from tests.conftest import find_paper

pytestmark = [pytest.mark.starter, pytest.mark.slow]


@pytest.fixture(scope="module")
def run(starter_run):
    return starter_run


def _pid(run, starter_root, needle):
    return find_paper(starter_root, needle).name


def test_every_paper_indexed_without_file_failures(run, starter_root):
    paper_dirs = sorted(p.name for p in starter_root.iterdir() if p.is_dir())
    assert sorted(p.paper_id for p in run.collection.papers) == paper_dirs
    for pid in paper_dirs:
        idx = run.indexes[pid]
        assert idx.main_pdf == "paper.pdf"
        assert not [w for w in idx.warnings if "failed" in w or "could not" in w], idx.warnings
    assert run.report["wall_seconds"] < 300


def test_health_gate_flags_raster_and_ocr_pages(run, starter_root):
    parsons = _pid(run, starter_root, "Parsons")
    for page in (12, 13):
        loc = run.store.resolve(pdf_anchor_id(parsons, "paper.pdf", page)).location
        assert loc["page_class"] == "raster_only" and loc["needs_vision"]
    stritt = _pid(run, starter_root, "Strittmatter")
    n_pages = run.store.resolve(f"{stritt}:paper.pdf").location["pages"]
    classes = {run.store.resolve(pdf_anchor_id(stritt, "paper.pdf", p)).location["page_class"] for p in range(1, n_pages + 1)}
    assert classes == {"ocr_layer"}
    meigs = _pid(run, starter_root, "Meigs")
    assert run.store.resolve(pdf_anchor_id(meigs, "paper.pdf", 1)).location["page_class"] == "text"


def test_allele_csv_ingests_and_quotes_raw_lines(run, starter_root):
    stritt = _pid(run, starter_root, "Strittmatter")
    rec = run.store.resolve(line_anchor_id(stritt, "data/table_1_allele_frequencies.csv", 4))
    assert rec is not None and rec.content_excerpt.startswith("E4,")
    sheet = run.indexes[stritt].get(f"{stritt}:data/table_1_allele_frequencies.csv")
    first_col = next(c for c in sheet.location["columns"] if c["index"] == 0)
    assert first_col["n_numeric"] == 0  # 'E2', 'E3', 'E4' are allele names, not numbers


def test_cohen_detection_limit_qualifier(run, starter_root):
    from reviewer.ingestion.table_loader import qualify

    cohen = _pid(run, starter_root, "Cohen")
    sheet = run.indexes[cohen].get(f"{cohen}:data/supplementary_tables_S1_to_S11.xlsx:Table S6").location
    legend = {lc["symbol"]: lc["qualifier"] for lc in sheet["qualifier_legend"]}
    assert legend == {"*": "below_detection_limit", "**": "above_detection_limit", "NA": "not_available"}
    assert sheet["footnote_rows"] and sheet["header_row"] == 3
    assert sheet["qualifier_counts"]["below_detection_limit"] > 1000
    examples = [c for c in run.indexes[cohen].qualified_cells if c.source_cell.startswith("Table S6!")]
    assert {c.qualifier for c in examples} == set(legend.values())
    assert all(c.qualifier_source in {lc["cell"] for lc in sheet["qualifier_legend"]} for c in examples)
    e5 = run.store.resolve(cell_anchor_id(cohen, "data/supplementary_tables_S1_to_S11.xlsx", "Table S6", "E5"))
    assert e5.content_excerpt == "*715.308"
    assert qualify(e5.content_excerpt, legend) == (715.308, "below_detection_limit")


def test_mathys_absolute_coordinates(run, starter_root):
    mathys = _pid(run, starter_root, "Mathys")
    sheet = run.indexes[mathys].get(f"{mathys}:data/supplementary_table_02.xlsx:Ex")
    assert sheet.location["header_row"] == 2 and sheet.location["data_start_row"] == 3
    rng = run.store.resolve(cell_anchor_id(mathys, "data/supplementary_table_02.xlsx", "Ex", "Y2", "AA2"))
    assert rng.location["values"] == [["late.pathology.mean", "early.pathology.mean", "IndModel.FC"]]


def test_parsons_composite_ids_and_slices(run, starter_root):
    parsons = _pid(run, starter_root, "Parsons")
    obj = run.indexes[parsons].get(object_anchor_id(parsons, "data/ParsonsGBM08.rda", "GeneAlterGBM"))
    assert obj.location["composite_ids"]["Gene"]["parsed_columns"] == ["Gene__symbol", "Gene__id"]
    hits = run.store.resolve(object_anchor_id(parsons, "data/ParsonsGBM08.rda", "GeneAlterGBM", "Gene=IDH1"))
    assert hits.location["n_rows"] == 4
    assert "IDH1@@" in hits.content_excerpt  # the raw composite ID is kept next to the parsed parts
    assert run.store.resolve(object_anchor_id(parsons, "data/ParsonsGBM08.rda", "GeneAlterGBM", "Gene=NOTAGENE")) is None


def test_supplied_code_is_indexed_not_run(run):
    flagged = [w for idx in run.indexes.values() for w in idx.warnings if "indexed statically" in w]
    code_files = [f for idx in run.indexes.values() for f in idx.files if f.kind == "code"]
    assert len(flagged) == len(code_files)


def test_text_only_sheets_find_their_header(run, starter_root):
    cohen = _pid(run, starter_root, "Cohen")
    for sheet in ("Table S1", "Table S2", "Table S4", "Table S7"):
        loc = run.indexes[cohen].get(f"{cohen}:data/supplementary_tables_S1_to_S11.xlsx:{sheet}").location
        assert (loc["title_rows"], loc["header_row"], loc["data_start_row"]) == ([1], 3, 4), sheet
