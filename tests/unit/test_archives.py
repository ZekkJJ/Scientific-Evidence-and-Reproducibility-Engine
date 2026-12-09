"""Data members of a supplied .zip are read like the folder's own files; nothing unsafe leaves the archive."""

from __future__ import annotations

import zipfile
from pathlib import Path

from reviewer.ingestion.archives import citable, expand_archives, safe_member
from reviewer.ingestion.discovery import build_paper
from reviewer.ingestion.ingest import ingest_collection


def _paper(tmp_path: Path) -> Path:
    paper = tmp_path / "in" / "paper_one"
    (paper / "data").mkdir(parents=True)
    (paper / "paper.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    with zipfile.ZipFile(paper / "data" / "S1 Data.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("S1 Data/buffers.csv", "buffer,rate\nA,1.5\nB,2.5\n")
        zf.writestr("__MACOSX/S1 Data/._buffers.csv", "junk")
        zf.writestr("S1 Data/run.py", "import os\nos.system('echo hi')\n")
        zf.writestr("../escape.csv", "a,b\n1,2\n")
        zf.writestr("inner.zip", b"PK\x05\x06" + b"\x00" * 18)
        zf.writestr("big.csv", "0," * 3_000_000)  # compresses ~3000:1, over the ratio cap
    return paper


def test_safe_members_and_citable_paths():
    assert safe_member("../x.csv") is None and safe_member("/etc/x.csv") is None and safe_member("C:/x.csv") is None
    assert safe_member("__MACOSX/._a.csv") is None and safe_member("dir/.hidden.csv") is None and safe_member("d/") is None
    assert safe_member("S1 Data/a.csv").as_posix() == "S1 Data/a.csv"
    assert citable(safe_member("S1 Data/rate (raw).csv")) == "S1_Data/rate_raw_.csv"


def test_only_safe_data_members_are_extracted_outside_the_input(tmp_path):
    paper_dir = _paper(tmp_path)
    paper = build_paper(paper_dir, "paper_one")
    notes = expand_archives(paper, tmp_path / "cache")
    members = [f for f in paper.files if f.in_archive]
    assert [f.source_path for f in members] == ["data/S1 Data.zip/S1_Data/buffers.csv"]
    assert members[0].kind == "csv" and str(members[0].abs_path).startswith(str(tmp_path / "cache"))
    assert not (tmp_path / "in" / "escape.csv").exists() and not (tmp_path / "escape.csv").exists()
    assert sorted(p.name for p in paper_dir.rglob("*")) == sorted(["data", "paper.pdf", "S1 Data.zip"])  # input untouched
    assert any("1 data member(s)" in n and "left inside" in n for n in notes)


def test_archive_members_are_citable_cells_after_ingestion(tmp_path):
    paper_dir = _paper(tmp_path)
    result = ingest_collection(paper_dir, tmp_path / "out", max_workers=1)
    anchor = result.store.resolve("paper_one:data/S1 Data.zip/S1_Data/buffers.csv!B2")
    assert anchor is not None and anchor.content_excerpt == "1.5"


def test_a_broken_archive_is_a_warning_not_a_failure(tmp_path):
    paper_dir = tmp_path / "p"
    paper_dir.mkdir()
    (paper_dir / "paper.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    (paper_dir / "data.zip").write_bytes(b"not a zip")
    paper = build_paper(paper_dir, "p")
    notes = expand_archives(paper, tmp_path / "cache")
    assert notes and "not readable" in notes[0] and not any(f.in_archive for f in paper.files)


def test_a_document_inside_a_supplied_archive_reaches_the_prompt(tmp_path):
    from reviewer.compiler.context import MAX_DOCS_CHARS, build_context

    paper_dir = tmp_path / "in" / "paper_two"
    paper_dir.mkdir(parents=True)
    (paper_dir / "paper.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    (paper_dir / "meta.json").write_text('{"k": "' + "x" * 300_000 + '"}', encoding="utf-8")  # one huge line
    for i in range(30):
        (paper_dir / f"note{i}.md").write_text("A note line.\n" * 400, encoding="utf-8")
    with zipfile.ZipFile(paper_dir / "S1_Data.zip", "w") as zf:
        zf.writestr("README.txt", "Column rate is in mM per minute.\n")
        zf.writestr("table.csv", "buffer,rate\nA,1.5\nB,2.5\n")
    result = ingest_collection(paper_dir, tmp_path / "out", max_workers=1)
    ctx = build_context(result.store, "paper_two")
    assert "paper_two:S1_Data.zip/README.txt:L1" in ctx.text_block or "S1_Data.zip/README.txt" in ctx.text_block
    assert len(ctx.text_block) < MAX_DOCS_CHARS + 10_000
