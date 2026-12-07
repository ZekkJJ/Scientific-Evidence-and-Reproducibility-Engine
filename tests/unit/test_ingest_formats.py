"""Loaders for formats beyond CSV/Excel/R: text tables, JSON records, Stata and other data frames, notebooks,
unreadable formats, regression-table cells and decorated printed numbers. Synthetic inputs only."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from reviewer.execution import sandbox
from reviewer.execution.tables import TableError, to_numeric
from reviewer.ingestion import formats
from reviewer.ingestion.discovery import EXT_KIND, classify, classify_file
from reviewer.ingestion.rdata_loader import profile_rdata_job
from reviewer.ingestion.table_loader import (
    parse_cell,
    parse_legend_line,
    parse_significance_legend,
    profile_csv,
    profile_grid,
    qualify,
    read_csv_rows,
)
from reviewer.ingestion.text_loader import notebook_cells, profile_notebook
from reviewer.textnorm import blind_targets, decorated_numbers, half_unit, mask_numbers, parse_reported_number
from tests.nonbio_fixtures import CALIBRATION_DAT, MEASUREMENTS_TXT, NOTEBOOK, README_TXT, REGRESSION_TSV, RESULTS, wages_frame


def write(tmp_path: Path, name: str, content: str | bytes) -> Path:
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")
    return p


# ---------------------------------------------------------------- classification


@pytest.mark.parametrize("name, content, kind", [
    ("data/measurements.txt", MEASUREMENTS_TXT, "csv"),                       # whitespace table, header row
    ("data/calibration.dat", CALIBRATION_DAT, "csv"),                         # commented header above the data
    ("data/genes.txt", "gene\tdescription\tlog2fc\nA1\tkinase, type 2\t1.5\nB2\tligase\t-0.3\nC3\tnone\t0.0\n", "csv"),
    ("data/values.txt", "site,year_n,value\nA,3,1.5\nB,4,2.5\nC,5,3.5\n", "csv"),   # comma-separated text file
    ("README.txt", README_TXT, "doc"),
    ("readme_data.txt", MEASUREMENTS_TXT, "doc"),                              # a README name always stays a doc
    ("notes.txt", "Run log\nrun 1 ok\nrun 2 ok\nrun 3 redo\n", "doc"),          # consistent rows, but no header/numbers
    ("meta.txt", "author Smith\nyear 2020\njournal Nature\nvolume 12\n", "doc"),
    ("code/requirements.txt", "numpy==2.0\npandas>=2.2\nscipy\n", "doc"),
    ("data/two_lines.txt", "a b\n1 2\n", "doc"),                                # too short to be sure
    ("data/headerless.txt", "1 2 3\n4 5 6\n7 8 9\n", "doc"),                    # no header row
    ("data/matrix.dat", "1 2 3\n4 5 6\n7 8 9\n", "other"),
    ("data/blob.dat", b"\x00\x01\x02binary\x00" * 20, "other"),
    ("data/results.json", json.dumps(RESULTS, indent=2), "csv"),
    ("data/compact.json", json.dumps(RESULTS), "csv"),
    ("data/wrapped.json", json.dumps({"meta": {"n": 6}, "data": RESULTS}), "csv"),
    ("data/split.json", json.dumps({"columns": ["x", "y"], "data": [[1, 2.5], [2, 3.5]]}), "csv"),
    ("data/config.json", json.dumps({"lr": 0.001, "layers": [64, 64]}), "doc"),
    ("data/nested.json", json.dumps([{"id": 1, "tags": ["a"]}, {"id": 2, "tags": []}]), "doc"),
    ("data/empty.json", "[]", "doc"),
    ("data/broken.json", "[{\"a\": 1},", "doc"),
    ("data/rows.jsonl", '{"id": 1, "score": 0.5}\n{"id": 2, "score": 0.7}\n', "csv"),
    ("data/events.jsonl", '{"id": 1, "payload": {"x": 1}}\n', "doc"),
])
def test_content_decides_txt_dat_json_kind(tmp_path, name, content, kind):
    p = write(tmp_path, name, content)
    assert classify_file(p, name) == kind


@pytest.mark.parametrize("rel, kind", [
    ("data/w.dta", "rdata"), ("data/s.sav", "rdata"), ("data/p.parquet", "rdata"), ("data/f.feather", "rdata"),
    ("analysis.do", "code"), ("a.SAS", "code"), ("q.sql", "code"), ("m.cpp", "code"), ("m.c", "code"), ("M.java", "code"),
    ("report.Rmd", "code"), ("report.qmd", "code"), ("nb.ipynb", "code"), ("x.pkl", "other"), ("x.h5", "other"),
])
def test_extension_kinds(rel, kind):
    assert classify(rel) == kind


def test_sandbox_and_discovery_share_code_suffixes():
    assert sandbox.CODE_SUFFIXES == {s for s, k in EXT_KIND.items() if k == "code"}
    assert {".do", ".sas", ".sql", ".cpp", ".c", ".java", ".rmd", ".qmd", ".ipynb"} <= sandbox.CODE_SUFFIXES


# ---------------------------------------------------------------- delimited text


def test_tsv_is_always_tab_separated(tmp_path):
    p = write(tmp_path, "t.tsv", "name\tamount\nSmith, J.\t1,234\nDoe, A.\t2,000\n")  # commas inside cells
    rows, delimiter = read_csv_rows(p)
    assert delimiter == "\t"
    assert rows == [(1, ["name", "amount"]), (2, ["Smith, J.", "1,234"]), (3, ["Doe, A.", "2,000"])]
    prof = profile_csv(p, "t.tsv")
    cols = {c["header"]: c for c in prof["columns"]}
    assert cols["amount"]["n_numeric"] == 2 and cols["name"]["n_text"] == 2


def test_whitespace_table_keeps_source_lines(tmp_path):
    p = write(tmp_path, "m.txt", MEASUREMENTS_TXT)
    rows, delimiter = read_csv_rows(p)
    assert delimiter == "whitespace"
    assert rows[0] == (1, ["load_N", "deflection_mm", "temperature_C"]) and rows[2] == (3, ["2.0", "1.21", "21.5"])
    prof = profile_csv(p, "data/m.txt")
    assert (prof["header_row"], prof["data_start_row"], prof["data_end_row"]) == (1, 2, 6)
    assert prof["record_lines"] == [1, 2, 3, 4, 5, 6]


def test_commented_header_becomes_the_header_row(tmp_path):
    p = write(tmp_path, "c.dat", CALIBRATION_DAT)
    rows, _ = read_csv_rows(p)
    assert rows[0] == (1, ["# Strain-gauge calibration, bench 2"])  # a comment stays one cell (a title)
    assert rows[1] == (2, ["strain_ue", "voltage_mV"])               # the commented header loses its marker
    prof = profile_csv(p, "c.dat")
    assert prof["title_rows"] == [1] and prof["header_row"] == 2 and prof["data_start_row"] == 3


def test_sniffer_rejects_ragged_and_prose_text():
    assert formats.sniff_text_table("a b c\n1 2 3\n4 5\n6 7 8\n") is None
    assert formats.sniff_text_table("x\ty\n1\t2\n3\t4\n5\t6\n").delimiter == "\t"
    assert formats.sniff_text_table("The study ran, as planned, in 2020.\nIt had 3 arms, 2 sites, 1 PI.\nDone, ok, yes.\n") is None


# ---------------------------------------------------------------- JSON records


def test_json_records_start_lines_and_typed_values(tmp_path):
    p = write(tmp_path, "r.json", json.dumps(RESULTS, indent=2))
    rows, delimiter = read_csv_rows(p)
    assert delimiter == "json"
    assert rows[0] == (1, ["model", "seed", "accuracy", "f1"])
    assert [ln for ln, _ in rows[1:]] == [2, 8, 14, 20, 26, 32]
    assert rows[4][1] == ["transformer", 1, 0.872, 0.86]
    prof = profile_csv(p, "r.json")
    assert prof["record_end_lines"][:2] == [1, 7] and prof["header_row"] == 1
    cols = {c["header"]: c for c in prof["columns"]}
    assert cols["accuracy"]["n_numeric"] == 6 and cols["model"]["n_text"] == 6


def test_compact_and_wrapped_json(tmp_path):
    rows, _ = read_csv_rows(write(tmp_path, "c.json", json.dumps(RESULTS)))
    assert {ln for ln, _ in rows} == {1}  # one line: every record cites L1
    prof = profile_csv(tmp_path / "c.json", "c.json")
    assert all(e >= s for s, e in zip(prof["record_lines"], prof["record_end_lines"]))
    wrapped = {"meta": {"source": "x"}, "data": [{"a": 1, "b": None}, {"a": 2, "c": "z"}]}
    rows, _ = read_csv_rows(write(tmp_path, "w.json", json.dumps(wrapped, indent=1)))
    assert rows[0][1] == ["a", "b", "c"] and rows[1][1] == [1, None, None] and rows[2][1] == [2, None, "z"]
    rows, delimiter = read_csv_rows(write(tmp_path, "s.jsonl", '{"id": 1}\n\n{"id": 2, "v": 0.5}\n'))
    assert delimiter == "jsonl" and rows == [(1, ["id", "v"]), (1, [1, None]), (3, [2, 0.5])]


def test_json_that_is_not_a_table_raises_instead_of_guessing(tmp_path):
    with pytest.raises(ValueError, match="not a table"):
        read_csv_rows(write(tmp_path, "cfg.json", json.dumps({"lr": 0.1})))


# ---------------------------------------------------------------- binary data frames


def test_stata_file_is_profiled_and_cached_like_r_data(tmp_path):
    p = tmp_path / "wages.dta"
    wages_frame().to_stata(p, write_index=False)
    prof = profile_rdata_job(str(p), "data/wages.dta", "f" * 64, str(tmp_path / "cache"))
    assert prof["error"] is None and prof["format"] == "Stata .dta"
    [obj] = prof["objects"]
    assert obj["object"] == "wages" and obj["type"] == "data.frame" and obj["n_rows"] == 12
    assert [c["name"] for c in obj["columns"]] == ["worker_id", "treated", "educ", "log_wage"]
    from reviewer.ingestion.cache import RunCache

    frames = RunCache(tmp_path / "cache").load("frames", "f" * 64)
    assert math.isclose(frames["wages"]["log_wage"].mean(), 2.0615, rel_tol=1e-9)


def test_stata_value_labels_become_categories(tmp_path):
    df = pd.DataFrame({"region": pd.Categorical(["north", "south", "north"]), "y": [1.0, 2.0, 3.0]})
    df.to_stata(tmp_path / "lab.dta", write_index=False)
    frames = formats.read_frame_file(tmp_path / "lab.dta")
    assert list(frames["lab"]["region"].astype(str)) == ["north", "south", "north"]


@pytest.mark.parametrize("name, package", [("x.parquet", "pyarrow"), ("x.feather", "pyarrow"), ("x.sav", "pyreadstat")])
def test_missing_reader_is_named_not_crashed(tmp_path, monkeypatch, name, package):
    monkeypatch.setattr(formats, "module_available", lambda m: False)
    p = write(tmp_path, name, b"PAR1" + b"\x00" * 16)
    reason = formats.unreadable_reason(p)
    assert reason.startswith("cannot read: ") and f"needs {package}, not installed" in reason
    with pytest.raises(ImportError, match="not installed"):
        formats.read_frame_file(p)
    prof = profile_rdata_job(str(p), name, "e" * 64, str(tmp_path / "cache"))  # the worker job reports, never raises
    assert "not installed" in prof["error"]


def test_installed_reader_means_readable(monkeypatch):
    monkeypatch.setattr(formats, "module_available", lambda m: True)
    assert formats.unreadable_reason("data/x.parquet") is None and formats.unreadable_reason("data/x.sav") is None


@pytest.mark.parametrize("name", ["x.pkl", "x.pickle", "x.h5", "x.mat", "x.npz", "x.sqlite"])
def test_unsupported_data_formats_have_a_reason(name):
    assert formats.unreadable_reason(name).startswith("cannot read: ")


def test_readable_formats_have_no_reason():
    for name in ("a.csv", "a.dta", "a.rda", "a.xlsx", "a.txt", "a.json", "a.py"):
        assert formats.unreadable_reason(name) is None


def test_actual_environment_reports_parquet_honestly():
    reason = formats.unreadable_reason("x.parquet")
    if formats.module_available("pyarrow") or formats.module_available("fastparquet"):
        assert reason is None
    else:
        assert reason == "cannot read: Parquet needs pyarrow, not installed"


# ---------------------------------------------------------------- notebooks


def test_notebook_code_cells_map_to_file_lines(tmp_path):
    p = write(tmp_path, "nb.ipynb", json.dumps(NOTEBOOK, indent=1, ensure_ascii=False) + "\n")
    raw = p.read_text(encoding="utf-8").splitlines()
    meta, cells = notebook_cells(p)
    assert meta["language"] == "python" and [c["cell"] for c in cells] == [1, 2, 3, 4, 5]
    cell3 = cells[2]
    assert cell3["lines"] == ["acc = [r['accuracy'] for r in results if r['model'] == 'transformer']", "print(sum(acc) / len(acc))"]
    for text, file_line in zip(cell3["lines"], cell3["line_map"]):
        assert json.loads(raw[file_line - 1].strip().rstrip(",")).rstrip("\n") == text
    assert cells[1]["line_map"][2] is not None  # the blank source line is mapped too
    prof, code = profile_notebook(p, "nb.ipynb")
    assert [c["cell"] for c in code] == [2, 3]  # the empty code cell 4 and markdown cells are not code anchors
    assert prof["n_cells"] == 5 and prof["n_code_cells"] == 2 and prof["title"] == "Training the classifier"
    assert prof["preview"][0] == {"line": cells[1]["line_map"][0], "cell": 2, "cell_line": 1, "text": "import json"}


def test_minified_and_v3_notebooks_still_index_cells(tmp_path):
    p = write(tmp_path, "min.ipynb", json.dumps(NOTEBOOK))
    _, cells = notebook_cells(p)
    assert cells[2]["source"].startswith("acc = ") and cells[2]["line_map"] == [None, None]
    v3 = {"nbformat": 3, "worksheets": [{"cells": [{"cell_type": "code", "input": ["x = 1\n", "y = 2"], "prompt_number": 4}]}]}
    _, cells = notebook_cells(write(tmp_path, "v3.ipynb", json.dumps(v3, indent=1)))
    assert cells[0]["lines"] == ["x = 1", "y = 2"] and cells[0]["execution_count"] == 4 and None not in cells[0]["line_map"]
    with pytest.raises(ValueError):
        notebook_cells(write(tmp_path, "bad.ipynb", "{not json"))


def test_supplied_code_anywhere_gets_cannot_run_receipts(tmp_path, monkeypatch):
    monkeypatch.setattr(sandbox, "docker_available", lambda: False)
    rels = ["code/analysis.do", "data/process.py", "supplements/plot.m", "run_all.sh", "notebook.ipynb", "data/process.py"]
    for rel in rels:
        write(tmp_path, rel, "print('never run')\n")
    receipts = sandbox.supplied_code_receipts("pid", tmp_path, rels)
    assert len(receipts) == 5  # duplicates collapse
    assert {r.input_anchors[0] for r in receipts} == {f"pid:{r}" for r in rels}
    assert all((r.status, r.reason, r.lane, r.computed_value) == ("cannot_run", "isolation_unavailable", "disabled", None)
               for r in receipts)


# ---------------------------------------------------------------- regression-table cells


SIG = {"*": "significance", "**": "significance", "***": "significance"}


@pytest.mark.parametrize("raw, legend, expected", [
    ("0.123***", None, (0.123, "footnoted", "***")),     # stars without a legend: kept, value usable only by policy
    ("0.123***", SIG, (0.123, "exact", "***")),           # stars the table defines as significance levels: exact
    ("-1.2**", SIG, (-1.2, "exact", "**")),
    ("(0.045)", None, (0.045, "other", "()")),            # SE? interval? accounting negative? a policy must decide
    ("(0.045)", SIG, (0.045, "exact", "()")),             # inside a regression table: a standard error
    ("[0.03]", SIG, (0.03, "exact", "[]")),
    ("(-0.12)", SIG, (-0.12, "exact", "()")),
    ("(0.045)***", SIG, (0.045, "exact", "()***")),
    ("(<0.001)", SIG, (0.001, "other", "()")),
    ("*715.308", {"*": "below_detection_limit"}, (715.308, "below_detection_limit", "*")),
    ("(n=12)", SIG, (None, None, "")),
    ("(1)", None, (1.0, "other", "()")),
    ("0.5", None, (0.5, "exact", "")),
    ("text", None, (None, None, "")),
])
def test_parse_cell_keeps_stars_and_brackets(raw, legend, expected):
    assert parse_cell(raw, legend) == expected
    assert qualify(raw, legend) == expected[:2]


@pytest.mark.parametrize("text, expected", [
    ("Standard errors in parentheses. * p<0.10, ** p<0.05, *** p<0.01", {"*": "p<0.10", "**": "p<0.05", "***": "p<0.01"}),
    ("Note: ***p < 0.01; **p < 0.05; *p < 0.1", {"***": "p < 0.01", "**": "p < 0.05", "*": "p < 0.1"}),
    ("*** significant at 1%, ** at 5%, * at 10%", {"***": "significant at 1%", "**": "at 5%", "*": "at 10%"}),
    ("*Below the limit of detection", {}),
    ("Table 2. Wages (p = 0.03 overall)", {}),
])
def test_parse_significance_legend(text, expected):
    assert parse_significance_legend(text) == expected


def test_legend_lines_for_significance_and_detection():
    assert parse_legend_line("* p < 0.05 versus placebo") == ("*", "significance")
    assert parse_legend_line("* below the limit of detection") == ("*", "below_detection_limit")
    assert parse_legend_line("† adjusted for age and sex") == ("†", "footnoted")


def test_regression_table_profile_and_numbers(tmp_path):
    p = write(tmp_path, "reg.tsv", REGRESSION_TSV)
    prof = profile_csv(p, "data/reg.tsv")
    assert (prof["header_row"], prof["data_start_row"], prof["footnote_rows"]) == (1, 2, [7])  # '(1)' '(2)' stay headers
    assert {lc["symbol"]: lc["qualifier"] for lc in prof["qualifier_legend"]} == SIG
    assert prof["annotation_counts"] == {"stars": 3, "parentheses": 3} and prof["qualifier_counts"] == {}
    ex = {e["source_cell"]: e for e in prof["annotation_examples"]}
    assert ex["reg.tsv!B2"]["annotation"] == "***" and ex["reg.tsv!B3"]["annotation"] == "()"
    legend = {lc["symbol"]: lc["qualifier"] for lc in prof["qualifier_legend"]}
    values, counts = to_numeric(pd.Series(["0.123***", "(0.016)", "", "12"], dtype=object), legend, None)
    assert np.allclose(values[[0, 1, 3]], [0.123, 0.016, 12.0]) and counts["exact"] == 3


def test_stars_without_a_legend_still_need_a_policy():
    s = pd.Series(["0.123***", "(0.016)", "0.5"], dtype=object)
    with pytest.raises(TableError, match="qualifier_policy"):
        to_numeric(s, {}, None)
    values, counts = to_numeric(s, {}, "use_reported_limit")
    assert np.allclose(values, [0.123, 0.016, 0.5]) and counts["footnoted"] == 1 and counts["other"] == 1


def test_profile_grid_unchanged_for_plain_footnotes():
    grid = [["Table S1"], ["id", "value"], ["a", "*0.2"], ["b", "1.5"], [], ["* Protein below the limit of detection"]]
    prof = profile_grid(grid, "S1")
    assert prof["qualifier_counts"] == {"below_detection_limit": 1}
    assert prof["annotation_counts"] == {"stars": 1}


# ---------------------------------------------------------------- decorated printed numbers (textnorm)


@pytest.mark.parametrize("text, value, half, stars, bracket", [
    ("0.123***", 0.123, 0.0005, "***", ""),
    ("-1.2**", -1.2, 0.05, "**", ""),
    ("−0.50*", -0.5, 0.005, "*", ""),
    ("(0.045)", 0.045, 0.0005, "", "()"),
    ("[0.03]", 0.03, 0.005, "", "[]"),
    ("(0.045)***", 0.045, 0.0005, "***", "()"),
    ("(0.21**)", 0.21, 0.005, "**", "()"),
    ("1,234", 1234.0, 0.5, "", ""),
    ("1.2 × 10^-3**", 0.0012, 0.00005, "**", ""),
])
def test_parse_reported_number(text, value, half, stars, bracket):
    n = parse_reported_number(text)
    assert n is not None and math.isclose(n.value, value) and math.isclose(n.half, half)
    assert (n.stars, n.bracket, n.annotation) == (stars, bracket, bracket + stars)


def test_parse_reported_number_bounds_percent_and_rejects():
    assert parse_reported_number("<0.001").relation == "<" and parse_reported_number("12.5%").percent
    for bad in ("(0.5, 0.7)", "n = 12", "", "(0.045", "0.1* (0.2)*", "abc"):
        assert parse_reported_number(bad) is None


def test_decorated_numbers_reads_a_regression_row():
    row = decorated_numbers("Education 0.052* 1045 (0.021) [0.03] −1.2** 2.5 × 10-3")
    assert [(n.value, n.stars, n.bracket) for n in row] == [
        (0.052, "*", ""), (1045.0, "", ""), (0.021, "", "()"), (0.03, "", "[]"), (-1.2, "**", ""), (0.0025, "", "")]


def test_existing_number_helpers_accept_decorated_prints():
    assert half_unit("0.123***", 0.123) == 0.0005 and half_unit("(0.045)", 0.045) == 0.0005
    assert half_unit("[0.03]", 0.03) == 0.005 and half_unit("-1.2**", -1.2) == 0.05
    # blinding still hides the coefficient inside its decoration (behaviour pinned in test_recheck)
    assert mask_numbers("Training 0.123*** (0.016)", blind_targets("0.123***", 0.123, "raw")) == "Training [masked]*** (0.016)"


# ---------------------------------------------------------------- ingest robustness (no worker processes needed)


def _small_paper(root: Path) -> Path:
    from tests.synthetic import make_text_pdf

    make_text_pdf(root / "paper.pdf", ["Results. Accuracy was 0.874 on the test set."])
    write(root, "data/compact.json", json.dumps(RESULTS))  # every record starts on line 1
    write(root, "data/m.txt", MEASUREMENTS_TXT)
    write(root, "notebook.ipynb", json.dumps(NOTEBOOK, indent=1))
    write(root, "data/legacy.sav", b"$FL2" + b"\x00" * 32)
    return root


def test_compact_json_records_share_one_line_anchor(tmp_path, monkeypatch):
    from reviewer.ingestion.ingest import ingest_collection

    monkeypatch.setattr(formats, "module_available", lambda m: False)  # .sav: pyreadstat treated as absent
    res = ingest_collection(_small_paper(tmp_path / "small"), tmp_path / "out", max_workers=1)
    idx = res.indexes["small"]
    kinds = {f.source_path: f.kind for f in idx.files}
    assert kinds == {"paper.pdf": "main_pdf", "data/compact.json": "csv", "data/m.txt": "csv", "notebook.ipynb": "code",
                     "data/legacy.sav": "rdata"}
    lines = [a.anchor_id for a in idx.anchors if a.source_path == "data/compact.json" and a.anchor_id.endswith(":L1")]
    assert lines == ["small:data/compact.json:L1"]
    assert res.report["unreadable"]["small"][0]["reason"] == "cannot read: SPSS .sav needs pyreadstat, not installed"
    assert [a.anchor_id for a in idx.anchors if ":cell" in a.anchor_id] == ["small:notebook.ipynb:cell2", "small:notebook.ipynb:cell3"]


def test_a_file_failing_midway_leaves_no_partial_anchors(tmp_path, monkeypatch):
    from reviewer.ingestion import ingest

    def boom(*a, **k):
        raise RuntimeError("cell indexing broke")

    monkeypatch.setattr(ingest, "_notebook_anchors", boom)
    res = ingest.ingest_collection(_small_paper(tmp_path / "small"), tmp_path / "out", max_workers=1)
    idx = res.indexes["small"]
    assert [a.anchor_id for a in idx.anchors if a.source_path == "notebook.ipynb"] == ["small:notebook.ipynb"]
    assert any("notebook.ipynb: ingestion failed (RuntimeError: cell indexing broke)" in w for w in idx.warnings)
    assert res.store.resolve("small:data/m.txt:L2") is not None  # the rest of the paper is intact


def test_json_keys_are_the_header_even_when_numeric(tmp_path):
    panel = [{"country": "A", "2019": 1.2, "2020": 1.3}, {"country": "B", "2019": 2.2, "2020": 2.4}]
    prof = profile_csv(write(tmp_path, "panel.json", json.dumps(panel, indent=1)), "panel.json")
    assert (prof["header_row"], prof["data_start_row"], prof["data_end_row"]) == (1, 2, 3)
    assert [c["header"] for c in prof["columns"]] == ["country", "2019", "2020"]
    assert [c["n_numeric"] for c in prof["columns"]] == [0, 2, 2]
