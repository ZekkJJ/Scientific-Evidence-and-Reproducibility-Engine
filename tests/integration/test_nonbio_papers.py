"""Judging papers may come from any field. Three synthetic non-biomedical papers (economics with Stata data, a
regression table and a do-file; machine learning with JSON results, a script and a notebook; physics with
whitespace text tables, a Parquet file and a pickle) must be ingested, reviewed and reported without a crash:
data files get the right kind and load as tables, code anywhere is indexed line by line and never run, and
formats that cannot be read are reported, not dropped."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from reviewer.adjudication.models import PaperDossier
from reviewer.cli import main as cli_main
from reviewer.execution.sandbox import docker_available, supplied_code_receipts
from reviewer.execution.tables import load_table
from reviewer.ingestion.ingest import ingest_collection, unreadable_files
from reviewer.supervisor import RunOptions, run
from tests.m4_helpers import RoutedLLM, routes_for
from tests.nonbio_fixtures import ECON, ML, NOTEBOOK, PHYS, make_nonbio_collection, nonbio_draft, pyarrow_installed

KINDS = {
    ECON: {"paper.pdf": "main_pdf", "README.md": "doc", "data/wages.dta": "rdata", "data/regression_table.tsv": "csv",
           "code/analysis.do": "code", "supplements/appendix.pdf": "supplement_pdf"},
    ML: {"paper.pdf": "main_pdf", "README.md": "doc", "data/results.json": "csv", "data/config.json": "doc",
         "code/train.py": "code", "notebook.ipynb": "code"},
    PHYS: {"paper.pdf": "main_pdf", "README.txt": "doc", "data/measurements.txt": "csv", "data/calibration.dat": "csv",
           "data/raw_scans.parquet": "rdata", "data/scan_cache.pkl": "other", "data/process.py": "code",
           "supplements/plot_results.m": "code", "run_all.sh": "code"},
}
CODE = {pid: sorted(p for p, k in kinds.items() if k == "code") for pid, kinds in KINDS.items()}


@pytest.fixture(scope="module")
def collection(tmp_path_factory):
    return make_nonbio_collection(tmp_path_factory.mktemp("nonbio"))


@pytest.fixture(scope="module")
def ingested(collection, tmp_path_factory):
    return ingest_collection(collection, tmp_path_factory.mktemp("nonbio_out"), max_workers=1)


def test_every_file_is_discovered_with_the_right_kind(ingested):
    assert sorted(ingested.indexes) == sorted(KINDS)  # three papers, no collection-level files
    for pid, kinds in KINDS.items():
        assert {f.source_path: f.kind for f in ingested.indexes[pid].files} == kinds
        failed = [w for w in ingested.indexes[pid].warnings if "ingestion failed" in w or "could not be parsed" in w]
        assert failed == [], failed


def test_new_table_formats_load_through_the_shared_table_type(ingested):
    store = ingested.store
    wages = load_table(store, f"{ECON}:data/wages.dta:wages")
    assert [c.header for c in wages.columns] == ["worker_id", "treated", "educ", "log_wage"] and len(wages.df) == 12
    reg = load_table(store, f"{ECON}:data/regression_table.tsv")
    col1, counts = reg.numeric("(1)", None)  # stars and (SE) defined by the table's own legend: no policy needed
    assert np.allclose(col1[[0, 1, 4]], [0.123, 0.016, 12.0]) and counts["exact"] == 3
    results = load_table(store, f"{ML}:data/results.json")
    acc, _ = results.numeric("accuracy", None)
    assert results.row_numbers == [2, 8, 14, 20, 26, 32] and np.isclose(acc[3:].mean(), 0.874)
    meas = load_table(store, f"{PHYS}:data/measurements.txt")
    temp, _ = meas.numeric("temperature_C", None)
    assert np.isclose(temp.mean(), 21.5) and meas.row_numbers == [2, 3, 4, 5, 6]
    cal = load_table(store, f"{PHYS}:data/calibration.dat")
    assert [c.header for c in cal.columns] == ["strain_ue", "voltage_mV"] and cal.row_numbers == [3, 4, 5, 6]
    # every record of a text or JSON table is citable by its source line
    rec = store.resolve(f"{ML}:data/results.json:L20")
    assert rec is not None and '"model": "transformer"' in rec.content_excerpt
    assert "2.0      1.21" in store.resolve(f"{PHYS}:data/measurements.txt:L3").content_excerpt


def test_code_anywhere_is_indexed_line_by_line(ingested):
    store = ingested.store
    for pid, files in CODE.items():
        for rel in files:
            assert store.resolve(f"{pid}:{rel}") is not None
            assert store.resolve(f"{pid}:{rel}:L1") is not None, rel
            assert any(w == f"{rel}: supplied code indexed statically (execution deferred)" for w in ingested.indexes[pid].warnings)
    assert "regress log_wage treated" in store.resolve(f"{ECON}:code/analysis.do:L3").content_excerpt
    # notebook: one anchor per code cell; 'cell 3 line 2' resolves to the raw file line holding that code
    cell = store.resolve(f"{ML}:notebook.ipynb:cell3")
    assert cell is not None and cell.source_type == "code_line"
    assert cell.content_excerpt == "".join(NOTEBOOK["cells"][2]["source"])
    line = store.resolve(f"{ML}:notebook.ipynb:L{cell.location['line_map'][1]}")
    assert "print(sum(acc) / len(acc))" in line.content_excerpt
    assert store.resolve(f"{ML}:notebook.ipynb:cell4") is None  # empty code cell
    nb = store.resolve(f"{ML}:notebook.ipynb")
    assert nb.location["n_code_cells"] == 2 and "import json" in nb.content_excerpt


def test_code_files_get_clean_cannot_run_receipts(ingested):
    for pid, files in CODE.items():
        index = ingested.indexes[pid]
        code = [f.source_path for f in index.files if f.kind == "code"]
        receipts = supplied_code_receipts(pid, Path(index.root_dir), code)
        assert sorted(r.input_anchors[0] for r in receipts) == [f"{pid}:{rel}" for rel in files]
        for r in receipts:
            assert r.status == "cannot_run" and r.computed_value is None and r.claim_id is None
            assert r.reason == ("execution_deferred" if docker_available() else "isolation_unavailable")


def test_unreadable_formats_are_reported_not_dropped(ingested):
    report = ingested.report["unreadable"]
    assert set(report) == {PHYS}
    reasons = {u["file"]: u["reason"] for u in report[PHYS]}
    assert "unpickling can execute code" in reasons["data/scan_cache.pkl"]
    if pyarrow_installed():
        assert "data/raw_scans.parquet" not in reasons
    else:
        assert reasons["data/raw_scans.parquet"] == "cannot read: Parquet needs pyarrow, not installed"
    index = ingested.indexes[PHYS]
    assert unreadable_files(index) == report[PHYS]
    for u in report[PHYS]:
        assert f"{u['file']}: {u['reason']}" in index.warnings
        assert ingested.store.resolve(u["anchor_id"]).location["unreadable"] == u["reason"]


@pytest.mark.slow
def test_no_llm_run_writes_a_dossier_for_every_paper(collection, tmp_path, capsys):
    assert cli_main(["--input", str(collection), "--output", str(tmp_path), "--no-llm", "--workers", "2"]) == 0
    assert "3 dossiers (0 full, 0 deterministic, 3 minimal)" in capsys.readouterr().out
    rep = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))
    assert rep["missing_outputs"] == [] and sorted(rep["papers_reviewed"]) == sorted(KINDS)
    for pid, files in CODE.items():
        d = PaperDossier.model_validate_json((tmp_path / "dossiers" / f"{pid}.json").read_text(encoding="utf-8"))
        assert d.paper_id == pid and d.main_claims and (tmp_path / "dossiers" / f"{pid}.md").exists()
        not_run = " ".join(a.text for a in d.data_and_code_check.could_not_be_run)
        for rel in files:
            assert f"Supplied code {rel} was not executed" in not_run, rel
    ingest_report = json.loads((tmp_path / "_artifacts" / "evidence" / "_ingest_report.json").read_text(encoding="utf-8"))
    assert {u["file"] for u in ingest_report["unreadable"][PHYS]} >= {"data/scan_cache.pkl"}
    phys = PaperDossier.model_validate_json((tmp_path / "dossiers" / f"{PHYS}.json").read_text(encoding="utf-8"))
    missing = " ".join(a.text for a in phys.reporting_gaps.missing_information)
    assert "data/scan_cache.pkl could not be read" in missing  # unreadable files reach the dossier, not just the report


@pytest.mark.slow
def test_routed_llm_run_checks_claims_on_the_new_formats(collection, tmp_path):
    clients: dict[str, RoutedLLM] = {}

    def factory(pid: str, role: str):
        if role != "main":
            return None
        clients[pid] = RoutedLLM(routes_for(nonbio_draft))
        return clients[pid]

    res = run(RunOptions(collection, tmp_path, workers=3, llm_factory=factory))
    assert res.report["missing_outputs"] == [] and not res.stragglers
    assert res.report["dossier_paths"] == {ECON: "full", ML: "full", PHYS: "full"}, res.report.get("paper_errors")
    for pid in KINDS:
        d = PaperDossier.model_validate_json((tmp_path / "dossiers" / f"{pid}.json").read_text(encoding="utf-8"))
        assert [v.verdict for v in d.evidence_check] == ["Verified"], (pid, d.evidence_check)
        ex = json.loads((tmp_path / "_artifacts" / "work" / pid / "execution" / f"{pid}.json").read_text(encoding="utf-8"))
        assert [r["status"] for r in ex["receipts"]] == ["ok"]
        assert sorted(r["input_anchors"][0] for r in ex["code_receipts"]) == [f"{pid}:{rel}" for rel in CODE[pid]]
        assert all(r["status"] == "cannot_run" for r in ex["code_receipts"])
    econ = json.loads((tmp_path / "_artifacts" / "work" / ECON / "execution" / f"{ECON}.json").read_text(encoding="utf-8"))
    assert np.isclose(econ["receipts"][0]["computed_value"], 0.123)  # OLS on the Stata file
