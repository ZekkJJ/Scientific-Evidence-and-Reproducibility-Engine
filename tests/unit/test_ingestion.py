"""Milestone 2 unit tests: discovery, health gate, qualifiers, layout, composite IDs, resolver.

Everything runs on synthetic inputs built in tests/synthetic.py; no starter paper is needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from reviewer.evidence.models import cell_anchor_id, line_anchor_id, object_anchor_id, pdf_anchor_id
from reviewer.ingestion.discovery import COLLECTION_ID, choose_main_pdf, classify, discover
from reviewer.ingestion.pdf_loader import classify_page, extract_pdf, find_labels
from reviewer.ingestion.table_loader import detect_layout, parse_legend_line, profile_grid, qualify, read_csv_rows
from tests.synthetic import make_collection, make_text_pdf

# ---------------------------------------------------------------- qualifiers


@pytest.mark.parametrize("raw, expected", [
    ("0.52", (0.52, "exact")),
    ("1,234.5", (1234.5, "exact")),
    ("-2e-05", (-2e-05, "exact")),
    (".5", (0.5, "exact")),
    ("*715.308", (715.308, "footnoted")),
    ("<0.01", (0.01, "other")),
    ("NA", (None, "not_available")),
    ("-", (None, "not_available")),
    ("E2", (None, None)),         # allele name, not an exponent-only number
    ("E4", (None, None)),
    ("1_000", (None, None)),
    ("-inf", (None, None)),
    ("37/105", (None, None)),
    ("APOE", (None, None)),
    ("", (None, None)),
    (None, (None, None)),
    (True, (None, None)),
    (3, (3.0, "exact")),
])
def test_qualify(raw, expected):
    assert qualify(raw) == expected


def test_qualify_uses_legend():
    legend = {"*": "below_detection_limit"}
    assert qualify("*0.20", legend) == (0.20, "below_detection_limit")
    assert qualify("0.20", legend) == (0.20, "exact")


@pytest.mark.parametrize("line, expected", [
    ("* Protein concentration below the limit of detection", ("*", "below_detection_limit")),
    ("** above the upper limit of quantification", ("**", "above_detection_limit")),
    ("NA: not available", ("NA", "not_available")),
    ("† adjusted for age and sex", ("†", "footnoted")),
    ("Table 1. Baseline characteristics", None),
])
def test_parse_legend_line(line, expected):
    assert parse_legend_line(line) == expected


# ---------------------------------------------------------------- layout and profile


def _grid():
    return [
        [None, None, None],
        ["Table S1. Marker concentrations", None, None],
        [None, "group A", None],
        ["sample", "marker_a", "marker_b"],
        ["s1", 1.5, "*0.20"],
        ["s2", 2.5, "3.1"],
        ["s3", 3.5, "NA"],
        [None, None, None],
        ["* Protein concentration below the limit of detection", None, None],
    ]


def test_detect_layout_absolute_rows():
    layout = detect_layout(_grid())
    assert layout["kind"] == "table"
    assert layout["title_rows"] == [2]
    assert layout["group_header_rows"] == [3]
    assert layout["header_row"] == 4
    assert layout["data_start_row"] == 5
    assert layout["data_end_row"] == 7
    assert layout["footnote_rows"] == [9]


def test_detect_layout_text_and_empty_sheets():
    assert detect_layout([[None], [None]])["kind"] == "empty"
    text = detect_layout([["notes"], ["free text here"], ["more"]])
    assert text["kind"] == "text_table" and text["header_row"] == 1 and text["data_end_row"] == 3


def test_profile_grid_qualifiers_keep_their_cells():
    prof = profile_grid(_grid(), "Data")
    assert prof["qualifier_legend"][0]["cell"] == "Data!A9"
    examples = {e["source_cell"]: e for e in prof["qualifier_examples"]}
    assert examples["Data!C5"]["qualifier"] == "below_detection_limit"
    assert examples["Data!C5"]["numeric_value"] == 0.20
    assert examples["Data!C5"]["qualifier_source"] == "Data!A9"
    assert examples["Data!C7"]["qualifier"] == "not_available"
    cols = {c["col"]: c for c in prof["columns"]}
    assert cols["B"]["header"] == "marker_a" and cols["B"]["group"] == "group A"
    assert cols["B"]["n_numeric"] == 3 and cols["A"]["n_text"] == 3
    assert prof["rows"][4] == ["s1", 1.5, "*0.20"]  # small sheets are copied whole, absolute rows


def test_read_csv_rows_tracks_record_start_lines(tmp_path):
    p = tmp_path / "t.csv"
    p.write_text('id,label\n1,"multi\nline"\n2,next\n', encoding="utf-8")
    rows, delimiter = read_csv_rows(p)
    assert delimiter == ","
    assert [line for line, _ in rows] == [1, 2, 4]
    assert rows[1][1] == ["1", "multi\nline"]


# ---------------------------------------------------------------- PDF health gate


@pytest.mark.parametrize("chars, frac, quality, images, expected", [
    (2000, 0.0, 0.95, 0, ("text", False)),
    (2000, 0.95, 0.92, 1, ("ocr_layer", False)),   # scanned page with a good OCR layer
    (2000, 0.95, 0.40, 1, ("ocr_layer", True)),    # scanned page, OCR too poor to quote
    (2000, 0.10, 0.30, 0, ("garbled", True)),
    (5, 1.0, 0.0, 1, ("raster_only", True)),
    (5, 0.0, 0.0, 0, ("low_text", False)),
    (5, 0.2, 0.0, 2, ("low_text", True)),
])
def test_classify_page(chars, frac, quality, images, expected):
    assert classify_page(chars, frac, quality, images) == expected


def test_extract_pdf_reads_text_and_labels(tmp_path):
    pdf = make_text_pdf(tmp_path / "x.pdf", ["Results\nTable 1 shows marker_a rises from 1.5 to 4.5 across samples."])
    rec = extract_pdf(pdf, "x.pdf")
    assert rec.error is None and len(rec.pages) == 1
    page = rec.pages[0]
    assert "marker_a rises from 1.5 to 4.5" in page.text
    assert page.page_class == "text" and not page.needs_vision
    assert "Table 1" in page.labels


def test_extract_pdf_survives_garbage(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf at all")
    rec = extract_pdf(bad, "bad.pdf")
    assert rec.pages == [] and rec.error


def test_find_labels_normalises():
    labels, captions = find_labels("see Fig 3 and Supplementary Table 2\nTable 4. Cohort summary statistics")
    assert labels == ["Fig. 3", "Supplementary Table 2", "Table 4"]
    assert captions == ["Table 4. Cohort summary statistics"]


# ---------------------------------------------------------------- discovery


def test_discovery_finds_papers_by_structure_not_name(tmp_path):
    root = make_collection(tmp_path / "coll")
    col = discover(root)
    ids = sorted(p.paper_id for p in col.papers)
    assert ids == ["nested_study", "study_alpha_renamed"]
    alpha = next(p for p in col.papers if p.paper_id == "study_alpha_renamed")
    assert alpha.main_pdf == "article.pdf"
    kinds = {f.source_path: f.kind for f in alpha.files}
    assert kinds["supplements/methods_supplement.pdf"] == "supplement_pdf"
    assert kinds["data/measurements.xlsx"] == "excel"
    assert kinds["data/frames.rda"] == "rdata"
    assert kinds["code/analysis.py"] == "code"
    beta = next(p for p in col.papers if p.paper_id == "nested_study")
    assert beta.main_pdf == "manuscript_v2.pdf"  # the larger *_supplementary.pdf is not the paper
    assert [f.source_path for f in col.collection_files] == ["README.md"]


def test_discovery_single_paper_folder(tmp_path):
    make_text_pdf(tmp_path / "solo" / "whatever.pdf", ["Some text long enough to be a page of a paper."])
    col = discover(tmp_path / "solo")
    assert [p.paper_id for p in col.papers] == ["solo"]
    assert col.papers[0].main_pdf == "whatever.pdf"


def test_discovery_duplicate_folder_names_get_unique_ids(tmp_path):
    make_text_pdf(tmp_path / "a" / "study" / "p.pdf", ["text " * 20])
    make_text_pdf(tmp_path / "b" / "study" / "p.pdf", ["text " * 20])
    ids = sorted(p.paper_id for p in discover(tmp_path).papers)
    assert ids == ["study", "study__2"]


def test_choose_main_pdf_prefers_conventional_name(tmp_path):
    make_text_pdf(tmp_path / "big_supp.pdf", ["x"], padding=50000)
    make_text_pdf(tmp_path / "paper.pdf", ["y"])
    assert choose_main_pdf(tmp_path).name == "paper.pdf"


@pytest.mark.parametrize("rel, kind", [
    ("data/x.TSV", "csv"), ("x.xls", "excel"), ("d/obj.RData", "rdata"), ("man/x.Rd", "doc"),
    ("DESCRIPTION", "doc"), ("run.R", "code"), ("fig.png", "image"), ("blob.bin", "other"), ("s.pdf", "supplement_pdf"),
])
def test_classify(rel, kind):
    assert classify(rel) == kind


# ---------------------------------------------------------------- R data


def test_split_composite_columns_keeps_raw_and_parses_levels():
    import numpy as np
    import pandas as pd

    from reviewer.ingestion.rdata_loader import split_composite_columns

    df = pd.DataFrame({
        "Gene": pd.Categorical(["MRPL55@@15731", "IDH1@@3417", None, "IDH1@@3417"]),
        "Name": ["alpha", "beta", "gamma", "delta"],
        "Value": [1.0, 2.0, np.nan, 4.0],
    })
    found = split_composite_columns(df)
    assert found == {"Gene": {"separator": "@@", "parsed_columns": ["Gene__symbol", "Gene__id"], "share_matching": 1.0}}
    assert list(df["Gene"].astype(object)) == ["MRPL55@@15731", "IDH1@@3417", np.nan, "IDH1@@3417"]  # raw kept
    assert list(df["Gene__symbol"].astype(object)[[0, 1, 3]]) == ["MRPL55", "IDH1", "IDH1"]
    assert list(df["Gene__id"].astype(object)[[0, 1, 3]]) == ["15731", "3417", "3417"]
    assert pd.isna(df["Gene__symbol"].iloc[2]) and pd.isna(df["Gene__id"].iloc[2])
    assert isinstance(df["Gene__symbol"].dtype, pd.CategoricalDtype)


def test_vectorized_factor_matches_r_semantics():
    import numpy as np

    from reviewer.ingestion.rdata_loader import _factor

    codes = np.ma.MaskedArray([2, 1, -2147483648, 3], mask=[False, False, True, False])
    cat = _factor(codes, {"levels": ["a", "b", "c"]}, ordered=False)
    assert list(cat.astype(object)[[0, 1, 3]]) == ["b", "a", "c"]
    assert cat.isna()[2]
    with pytest.raises(ValueError):
        _factor(np.array([4]), {"levels": ["a", "b", "c"]}, ordered=False)


# ---------------------------------------------------------------- end to end: ingest + resolver


@pytest.fixture(scope="module")
def ingested(tmp_path_factory):
    from reviewer.ingestion.ingest import ingest_collection

    base = tmp_path_factory.mktemp("m2")
    root = make_collection(base / "coll")
    return ingest_collection(root, base / "out", max_workers=1)


@pytest.mark.slow
def test_ingest_builds_one_index_per_paper(ingested):
    assert set(ingested.indexes) == {"study_alpha_renamed", "nested_study", COLLECTION_ID}
    alpha = ingested.indexes["study_alpha_renamed"]
    assert alpha.main_pdf == "article.pdf"
    assert not [w for w in alpha.warnings if "failed" in w or "could not" in w], alpha.warnings
    assert any("indexed statically" in w for w in alpha.warnings)  # supplied code is never executed here
    out = Path(ingested.report["input_dir"])
    assert out.name == "coll"
    assert ingested.report["n_anchors"]["study_alpha_renamed"] > 10


@pytest.mark.slow
def test_resolver_materialized_and_lazy_anchors(ingested):
    store = ingested.store
    pid = "study_alpha_renamed"
    page = store.resolve(pdf_anchor_id(pid, "article.pdf", 2))
    assert page is not None and "Fig. 2" in page.content_excerpt
    # absolute coordinates: blank row 1 is kept, so the title is A2 and s1/marker_b is C4
    assert store.resolve(cell_anchor_id(pid, "data/measurements.xlsx", "Data", "A2")).content_excerpt.startswith("Table S1")
    assert store.resolve(cell_anchor_id(pid, "data/measurements.xlsx", "Data", "C4")).content_excerpt == "*0.20"
    rng = store.resolve(cell_anchor_id(pid, "data/measurements.xlsx", "Data", "B4", "C5"))
    assert rng.location["values"] == [["1.5", "*0.20"], ["2.5", "3.1"]]
    record = store.resolve(line_anchor_id(pid, "data/table.csv", 3))  # a record spanning lines 3-4
    assert record.content_excerpt == '2,"multi\nline",E2'
    assert record.location["cells"] == ["2", "multi\nline", "E2"] and record.location["end_line"] == 4
    assert store.resolve(line_anchor_id(pid, "data/table.csv", 3, 4)).content_excerpt == '2,"multi\nline",E2'
    assert store.resolve(line_anchor_id(pid, "code/analysis.py", 3)).content_excerpt == "print(math.sqrt(2))"
    hits = store.resolve(object_anchor_id(pid, "data/frames.rda", "Alter", "Gene=IDH1"))
    assert hits is not None and hits.location["n_rows"] == 2  # matched through Gene__symbol
    assert store.resolve(object_anchor_id(pid, "data/frames.rda", "Alter", "Gene=IDH1@@3417")).location["n_rows"] == 2


@pytest.mark.slow
@pytest.mark.parametrize("bad", [
    "study_alpha_renamed:article.pdf:p9",
    "study_alpha_renamed:data/measurements.xlsx:Data!C99",
    "study_alpha_renamed:data/measurements.xlsx:Nope!A1",
    "study_alpha_renamed:data/measurements.xlsx:Data!A1:Z999",   # over the range cap
    "study_alpha_renamed:data/table.csv:L99",
    "study_alpha_renamed:data/frames.rda:Alter:Gene=NOTAGENE",
    "study_alpha_renamed:data/missing.csv:L1",
    "unknown_paper:article.pdf:p1",
    "no-colon-at-all",
])
def test_resolver_rejects_fabricated_anchors(ingested, bad):
    assert ingested.store.resolve(bad) is None


@pytest.mark.slow
def test_workbook_profile_carries_legend_and_qualified_cells(ingested):
    alpha = ingested.indexes["study_alpha_renamed"]
    sheet = alpha.get("study_alpha_renamed:data/measurements.xlsx:Data")
    assert sheet is not None
    assert sheet.location["header_row"] == 3 and sheet.location["footnote_rows"] == [9]
    cells = {c.source_cell: c for c in alpha.qualified_cells}
    assert cells["Data!C4"].qualifier == "below_detection_limit"
    assert cells["Data!C4"].qualifier_source == "Data!A9"


@pytest.mark.slow
def test_store_reload_from_disk(ingested):
    from reviewer.evidence.store import EvidenceStore

    out = Path(ingested.store.cache.base).parent
    reloaded = EvidenceStore.load(out)
    assert set(reloaded.indexes) == set(ingested.indexes)
    assert reloaded.resolve(cell_anchor_id("study_alpha_renamed", "data/measurements.xlsx", "Data", "C4")).content_excerpt == "*0.20"


def test_detect_layout_text_only_table_with_title():
    """All-text tables (IDs, categories) still get title / header / data / footnote rows, not header row 1."""
    grid = [["Table S9. Patient characteristics", None, None], [None, None, None], ["Patient ID", "Sex", "Stage"],
            ["A1", "Male", "I"], ["A2", "Female", "II"], ["A3", "Male", "III"], [None, None, None],
            ["NA: Not applicable", None, None]]
    lay = detect_layout(grid)
    assert lay["kind"] == "text_table"
    assert (lay["title_rows"], lay["header_row"], lay["data_start_row"], lay["data_end_row"], lay["footnote_rows"]) == ([1], 3, 4, 6, [8])
