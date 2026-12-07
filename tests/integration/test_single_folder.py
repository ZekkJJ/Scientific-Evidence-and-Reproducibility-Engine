"""Judges may point the CLI at a single paper folder (paper.pdf, README.md, data/, supplements/) instead of
a collection. It must be reviewed as a one-paper collection named after the folder, never split into
extra "papers" for its data/ or supplements/ sub-folders."""

from __future__ import annotations

import json

import pytest

from reviewer.adjudication.models import CollectionSummary, PaperDossier
from reviewer.cli import main as cli_main
from reviewer.ingestion.discovery import discover, is_paper_folder
from reviewer.ingestion.ingest import ingest_collection
from tests.m4_helpers import CLEAN_PAGES, make_trial_paper
from tests.synthetic import make_text_pdf

README = "# Study folder\n\nThe paper, its trial workbook and one supplementary methods PDF.\n"


def paper_folder(folder, supplement_dir="supplements", pages=CLEAN_PAGES):
    make_trial_paper(folder, pages)
    (folder / "README.md").write_text(README, encoding="utf-8")
    make_text_pdf(folder / supplement_dir / "methods_supplement.pdf", ["Supplementary methods: sites were sampled at random."])
    return folder


def outputs(out):
    return sorted(p.name for p in (out / "dossiers").iterdir())


@pytest.mark.slow
def test_cli_reviews_a_single_paper_folder(tmp_path):
    folder = paper_folder(tmp_path / "my_study_2021")
    out = tmp_path / "out"
    assert cli_main(["--input", str(folder), "--output", str(out), "--no-llm", "--workers", "1"]) == 0
    assert outputs(out) == ["my_study_2021.json", "my_study_2021.md"]
    rep = json.loads((out / "run_report.json").read_text(encoding="utf-8"))
    assert rep["papers_reviewed"] == ["my_study_2021"] and rep["missing_outputs"] == []
    d = PaperDossier.model_validate_json((out / "dossiers" / "my_study_2021.json").read_text(encoding="utf-8"))
    assert d.paper_id == "my_study_2021"
    cs = CollectionSummary.model_validate_json((out / "collection_summary.json").read_text(encoding="utf-8"))
    assert cs.paper_ids == ["my_study_2021"] and (out / "collection_summary.md").exists()


def test_single_folder_indexes_readme_data_and_supplements(tmp_path):
    folder = paper_folder(tmp_path / "solo_paper")
    res = ingest_collection(folder, tmp_path / "artifacts", max_workers=1)
    assert list(res.indexes) == ["solo_paper"]  # no _collection group, no data/ or supplements/ "papers"
    idx = res.indexes["solo_paper"]
    kinds = {f.source_path: f.kind for f in idx.files}
    assert idx.main_pdf == "paper.pdf" and kinds["README.md"] == "doc"
    assert kinds["supplements/methods_supplement.pdf"] == "supplement_pdf" and kinds["data/trial.xlsx"] == "excel"
    readme = res.store.resolve("solo_paper:README.md")
    assert readme is not None and "trial workbook" in readme.content_excerpt
    assert res.store.resolve("solo_paper:README.md:L3-L3") is not None  # line-level citation of the README


@pytest.mark.parametrize("supplement_dir", ["supplements", "supplementary_materials", "Extended Data"])
def test_supplement_folders_are_never_split_into_papers(tmp_path, supplement_dir):
    folder = tmp_path / "study"
    make_text_pdf(folder / "paper.pdf", ["Main paper text, long enough to be a page."])
    (folder / "README.md").write_text(README, encoding="utf-8")
    (folder / "data").mkdir()
    (folder / "data" / "t.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    make_text_pdf(folder / supplement_dir / "s1.pdf", ["Supplementary table S1."])
    col = discover(folder)
    assert [p.paper_id for p in col.papers] == ["study"] and col.papers[0].main_pdf == "paper.pdf"
    assert col.collection_files == []


def test_unconventional_main_pdf_with_one_supplement_folder_is_one_paper(tmp_path):
    folder = tmp_path / "smith_2020"
    make_text_pdf(folder / "smith2020_article.pdf", ["Main paper text."], padding=5000)
    make_text_pdf(folder / "supplementary_information" / "s1.pdf", ["Supplement."])
    assert is_paper_folder(folder)
    col = discover(folder)
    assert [p.paper_id for p in col.papers] == ["smith_2020"] and col.papers[0].main_pdf == "smith2020_article.pdf"


def test_collections_are_unchanged(tmp_path):
    root = tmp_path / "collection"
    paper_folder(root / "alpha_trial")
    paper_folder(root / "beta_trial", supplement_dir="supplementary_materials")
    (root / "README.md").write_text("Collection readme.\n", encoding="utf-8")
    assert not is_paper_folder(root)
    col = discover(root)
    assert sorted(p.paper_id for p in col.papers) == ["alpha_trial", "beta_trial"]
    assert [f.source_path for f in col.collection_files] == ["README.md"]
    # a stray PDF at the collection root does not turn the collection into one paper
    make_text_pdf(root / "instructions.pdf", ["How to use this collection."])
    assert not is_paper_folder(root)
    assert sorted(p.paper_id for p in discover(root).papers) == ["alpha_trial", "beta_trial"]


@pytest.mark.slow
def test_cli_collection_still_reviews_every_paper(tmp_path):
    root = tmp_path / "collection"
    paper_folder(root / "alpha_trial")
    paper_folder(root / "beta_trial")
    out = tmp_path / "out"
    assert cli_main(["--input", str(root), "--output", str(out), "--no-llm", "--workers", "2"]) == 0
    assert outputs(out) == ["alpha_trial.json", "alpha_trial.md", "beta_trial.json", "beta_trial.md"]
