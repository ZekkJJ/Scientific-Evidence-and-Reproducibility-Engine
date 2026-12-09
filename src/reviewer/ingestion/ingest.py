"""Pass 1 orchestrator: discover, extract and index every file of every paper.

Workbooks and binary data-frame files (R, Stata, ...) are profiled in a ProcessPoolExecutor, submitted
first so they overlap with PDF, CSV and text extraction in the main process. One failing file becomes a
warning in that paper's index; it never aborts the paper or the collection.

A data file in a format this installation cannot read (Parquet without pyarrow, SPSS without pyreadstat,
pickles, HDF5, ...) is still listed: its file anchor carries `location["unreadable"]`, the paper gets a
warning, and the ingest report lists it under "unreadable". Nothing is silently dropped.
"""

from __future__ import annotations

import os
import time
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from reviewer.evidence.models import (
    EvidenceAnchor,
    PaperEvidenceIndex,
    QualifiedCell,
    SourceFile,
    line_anchor_id,
    object_anchor_id,
    pdf_anchor_id,
    sheet_anchor_id,
)
from reviewer.evidence.store import FILE_SOURCE_TYPE, EvidenceStore, save_index, write_json
from reviewer.ingestion.archives import expand_archives
from reviewer.ingestion.cache import RunCache
from reviewer.ingestion.discovery import COLLECTION_ID, Collection, DiscoveredFile, Paper, discover, sha256_file
from reviewer.ingestion.formats import frame_format, unreadable_reason
from reviewer.ingestion.pdf_loader import PdfRecord, extract_pdf
from reviewer.ingestion.rdata_loader import profile_rdata_job
from reviewer.ingestion.table_loader import profile_csv, profile_workbook_job
from reviewer.ingestion.text_loader import (
    MAX_NOTEBOOK_CELL_ANCHORS,
    notebook_cell_anchor_id,
    profile_notebook,
    profile_text,
    read_text_lines,
)

JOB_TIMEOUT_SECONDS = 300
MAX_CSV_LINE_ANCHORS = 500


@dataclass
class IngestResult:
    collection: Collection
    indexes: dict[str, PaperEvidenceIndex]
    store: EvidenceStore
    report: dict[str, Any] = field(default_factory=dict)


def _default_workers() -> int:
    return max(1, min(4, (os.cpu_count() or 2) - 1))


def _anchor(pid: str, f: DiscoveredFile, sha: str, anchor_id: str, source_type: str, location: dict, excerpt: str) -> EvidenceAnchor:
    return EvidenceAnchor(anchor_id=anchor_id, paper_id=pid, source_path=f.source_path, source_type=source_type,
                          location=location, content_excerpt=excerpt, sha256=sha)


def _pdf_anchors(pid: str, f: DiscoveredFile, sha: str, rec: PdfRecord) -> list[EvidenceAnchor]:
    source_type = "pdf_text" if f.kind == "main_pdf" else "supplement_pdf"
    return [_anchor(pid, f, sha, pdf_anchor_id(pid, f.source_path, p.page), source_type, p.location(), p.text) for p in rec.pages]


def _sheet_anchors(pid: str, f: DiscoveredFile, sha: str, prof: dict) -> tuple[list[EvidenceAnchor], list[QualifiedCell]]:
    anchors, cells = [], []
    for sheet in prof.get("sheets", []):
        header = [c["header"] for c in sheet["columns"] if c.get("header") not in (None, "")]
        excerpt = f"{sheet['sheet']}: {sheet['n_rows']} rows x {sheet['n_cols']} cols; header row {sheet['header_row']}: " + " | ".join(map(str, header[:40]))
        anchors.append(_anchor(pid, f, sha, sheet_anchor_id(pid, f.source_path, sheet["sheet"]), "excel_sheet", sheet, excerpt))
        cells.extend(QualifiedCell(**ex) for ex in sheet.get("qualifier_examples", []))
    return anchors, cells


def _csv_anchors(pid: str, f: DiscoveredFile, sha: str, prof: dict) -> tuple[list[EvidenceAnchor], list[QualifiedCell]]:
    """One anchor per record, ID'd by its first line; the excerpt is the raw source text (quotable)."""
    anchors = []
    seen: set[str] = set()
    rows = prof.get("rows") or []
    lines = read_text_lines(f.abs_path) if rows else []
    for line_no, end_no, row in zip(prof.get("record_lines", []), prof.get("record_end_lines", []), rows):
        if len(anchors) >= MAX_CSV_LINE_ANCHORS:
            break
        if not any(str(v).strip() for v in row if v is not None):
            continue  # blank line
        anchor_id = line_anchor_id(pid, f.source_path, line_no)
        if anchor_id in seen:
            continue  # records sharing a line (compact JSON): the first one cites the line
        seen.add(anchor_id)
        anchors.append(_anchor(pid, f, sha, anchor_id, "csv",
                               {"line": line_no, "end_line": end_no, "cells": ["" if v is None else str(v) for v in row]},
                               "\n".join(lines[line_no - 1:end_no])))
    cells = [QualifiedCell(**ex) for ex in prof.get("qualifier_examples", [])]
    return anchors, cells


def _rdata_anchors(pid: str, f: DiscoveredFile, sha: str, prof: dict) -> list[EvidenceAnchor]:
    out = []
    for obj in prof.get("objects", []):
        cols = ", ".join(f"{c['name']}:{c['dtype']}" for c in obj.get("columns", []))
        excerpt = f"{obj['object']} ({obj['type']}, {obj.get('n_rows', obj.get('length'))} rows): {cols}"
        out.append(_anchor(pid, f, sha, object_anchor_id(pid, f.source_path, obj["object"]), "rdata_object", obj, excerpt))
    return out


def _file_anchor(pid: str, f: DiscoveredFile, sha: str, location: dict, excerpt: str) -> EvidenceAnchor:
    return _anchor(pid, f, sha, f"{pid}:{f.source_path}", FILE_SOURCE_TYPE[f.kind], {"kind": f.kind, **location}, excerpt)


def _notebook_anchors(pid: str, f: DiscoveredFile, sha: str, cells: list[dict]) -> list[EvidenceAnchor]:
    """One anchor per non-empty code cell, `{pid}:{file}:cell{n}`; its excerpt is the cell's source."""
    out = []
    for c in cells[:MAX_NOTEBOOK_CELL_ANCHORS]:
        location = {"cell": c["cell"], "cell_type": c["cell_type"], "start_line": c["start_line"], "end_line": c["end_line"],
                    "line_map": c["line_map"], "execution_count": c["execution_count"]}
        out.append(_anchor(pid, f, sha, notebook_cell_anchor_id(pid, f.source_path, c["cell"]), "code_line", location, c["source"]))
    return out


def unreadable_files(index: PaperEvidenceIndex) -> list[dict[str, str]]:
    """Files of a paper that were found but could not be read, with the reason (for reports and dossiers)."""
    return [{"anchor_id": a.anchor_id, "file": a.source_path, "reason": str(a.location["unreadable"])}
            for a in index.anchors if a.location.get("unreadable")]


# Numeric libraries start one thread per core in every worker, each with its own buffers; on a machine short of
# memory one worker can die, and a dead worker breaks the whole pool. Profiling a table needs no parallel maths.
WORKER_THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def _rerun_isolated(job, args: tuple) -> dict[str, Any]:
    """Parse one data file again in a fresh one-worker pool: never in this process, which a crash would end."""
    with ProcessPoolExecutor(max_workers=1) as solo:
        return solo.submit(job, *args).result(timeout=JOB_TIMEOUT_SECONDS)


def heavy_result(fut: Future, rerun: tuple | None, source_path: str, warnings: list[str]) -> dict[str, Any]:
    """A data file's profile from the pool. If the pool broke (a worker died, often from lack of memory), the file is
    parsed again on its own instead of being lost with every other file still queued in that pool."""
    try:
        return fut.result(timeout=JOB_TIMEOUT_SECONDS)
    except FutureTimeout:
        return {"error": f"timed out after {JOB_TIMEOUT_SECONDS}s"}
    except BrokenProcessPool:
        if rerun is None:
            return {"error": "the worker process parsing it was lost"}
        warnings.append(f"{source_path}: its worker process was lost (another file may have exhausted memory); "
                        f"parsed again on its own")
        try:
            return _rerun_isolated(*rerun)
        except Exception as exc:  # noqa: BLE001 - lost twice: the file is reported unparsed, the paper goes on
            return {"error": f"the worker process was lost twice ({type(exc).__name__})"}


def _ingest_files(pid: str, root: Path, files: list[DiscoveredFile], hashes: dict[Path, str],
                  futures: dict[Path, Future], main_pdf: str | None, timings: list[dict],
                  reruns: dict[Path, tuple] | None = None) -> PaperEvidenceIndex:
    anchors: list[EvidenceAnchor] = []
    cells: list[QualifiedCell] = []
    warnings: list[str] = []
    for f in files:
        sha = hashes[f.abs_path]
        t0 = time.perf_counter()
        n_anchors, n_cells = len(anchors), len(cells)
        try:
            unreadable = unreadable_reason(f.abs_path) if f.kind in ("rdata", "other") else None
            if unreadable:
                warnings.append(f"{f.source_path}: {unreadable}")
                fmt = frame_format(f.abs_path)
                anchors.append(_file_anchor(pid, f, sha, {"unreadable": unreadable, **({"format": fmt.label} if fmt else {})},
                                            f"{f.source_path} ({f.size_bytes} bytes): {unreadable}"))
            elif f.kind in ("main_pdf", "supplement_pdf"):
                rec = extract_pdf(f.abs_path, f.source_path)
                if rec.error:
                    warnings.append(f"{f.source_path}: unreadable PDF ({rec.error})")
                anchors.append(_file_anchor(pid, f, sha, {"pages": len(rec.pages)}, f"PDF, {len(rec.pages)} pages"))
                anchors.extend(_pdf_anchors(pid, f, sha, rec))
                for p in rec.pages:
                    if p.needs_vision:
                        warnings.append(f"{f.source_path} p{p.page}: {p.page_class}, needs vision")
                    elif p.page_class == "ocr_layer":
                        warnings.append(f"{f.source_path} p{p.page}: scanned page with OCR text; quotes need fuzzy matching")
            elif f.kind == "csv":
                prof = profile_csv(f.abs_path, f.source_path)
                anchors.append(_file_anchor(pid, f, sha, prof, f"CSV, {prof['n_records']} records"))
                a, c = _csv_anchors(pid, f, sha, prof)
                anchors.extend(a)
                cells.extend(c)
            elif f.kind == "code" and f.abs_path.suffix.lower() == ".ipynb":
                try:
                    prof, nb_cells = profile_notebook(f.abs_path, f.source_path)
                except ValueError as exc:  # broken notebook JSON: index the raw lines instead
                    warnings.append(f"{f.source_path}: notebook JSON unreadable ({exc}); indexed as plain text")
                    prof, nb_cells = profile_text(f.abs_path, f.source_path), []
                anchors.append(_file_anchor(pid, f, sha, prof, "\n".join(p["text"] for p in prof["preview"][:15])))
                anchors.extend(_notebook_anchors(pid, f, sha, nb_cells))
                warnings.append(f"{f.source_path}: supplied code indexed statically (execution deferred)")
            elif f.kind in ("doc", "code"):
                prof = profile_text(f.abs_path, f.source_path)
                anchors.append(_file_anchor(pid, f, sha, prof, "\n".join(p["text"] for p in prof["preview"][:15])))
                if f.kind == "code":
                    warnings.append(f"{f.source_path}: supplied code indexed statically (execution deferred)")
            elif f.kind in ("excel", "rdata"):
                fut = futures[f.abs_path]
                t_wait = time.perf_counter()
                prof = heavy_result(fut, (reruns or {}).get(f.abs_path), f.source_path, warnings)
                t0 = t_wait
                if prof.get("error"):
                    warnings.append(f"{f.source_path}: could not be parsed ({prof['error']})")
                    anchors.append(_file_anchor(pid, f, sha, {"error": prof["error"]}, "unparsed data file"))
                elif f.kind == "excel":
                    names = [s["sheet"] for s in prof["sheets"]]
                    anchors.append(_file_anchor(pid, f, sha, {"engine": prof["engine"], "sheets": names}, f"Workbook sheets: {', '.join(names)}"))
                    a, c = _sheet_anchors(pid, f, sha, prof)
                    anchors.extend(a)
                    cells.extend(c)
                else:
                    names = [o["object"] for o in prof["objects"]]
                    fmt = prof.get("format") or "R data"
                    anchors.append(_file_anchor(pid, f, sha, {"objects": names, "format": fmt}, f"{fmt} objects: {', '.join(names)}"))
                    anchors.extend(_rdata_anchors(pid, f, sha, prof))
                timings.append({"paper_id": pid, "file": f.source_path, "worker_seconds": prof.get("seconds")})
            else:
                anchors.append(_file_anchor(pid, f, sha, {}, f"{f.kind} file, {f.size_bytes} bytes"))
        except Exception as exc:  # one bad file never sinks the paper
            del anchors[n_anchors:], cells[n_cells:]  # drop its partial anchors (no duplicate file anchor IDs)
            warnings.append(f"{f.source_path}: ingestion failed ({type(exc).__name__}: {exc})")
            anchors.append(_file_anchor(pid, f, sha, {"error": str(exc)}, "ingestion failed"))
        timings.append({"paper_id": pid, "file": f.source_path, "main_seconds": round(time.perf_counter() - t0, 3)})

    return PaperEvidenceIndex(
        paper_id=pid, root_dir=str(root), main_pdf=main_pdf,
        files=[SourceFile(source_path=f.source_path, kind=f.kind, size_bytes=f.size_bytes, sha256=hashes[f.abs_path],
                          disk_path=str(f.abs_path) if f.in_archive else None) for f in files],
        anchors=anchors, qualified_cells=cells, warnings=warnings,
    )


def select_papers(collection: Collection, only: str | list[str] | None) -> Collection:
    """Keep papers whose folder name contains any of the filters (case-insensitive); collection files stay."""
    if not only:
        return collection
    needles = [only.casefold()] if isinstance(only, str) else [o.casefold() for o in only]
    papers = [p for p in collection.papers if any(n in p.paper_id.casefold() for n in needles)]
    return Collection(root=collection.root, papers=papers, collection_files=collection.collection_files)


def _open_archives(paper: Paper, dest: Path) -> list[str]:
    """Data members of the paper's .zip files join its files; a failure here never stops the paper."""
    try:
        return expand_archives(paper, dest)
    except Exception as exc:  # noqa: BLE001 - the paper is reviewed without its archives
        return [f"archives not opened: {type(exc).__name__}: {exc}"]


def ingest_collection(input_dir: str | Path, output_dir: str | Path, max_workers: int | None = None,
                      only: str | list[str] | None = None) -> IngestResult:
    started = time.perf_counter()
    out = Path(output_dir)
    collection = select_papers(discover(input_dir), only)
    cache = RunCache(out / ".cache")
    archive_notes = {p.paper_id: _open_archives(p, cache.base / "archives") for p in collection.papers}
    groups: list[tuple[str, Path, list[DiscoveredFile], str | None]] = [
        (p.paper_id, p.root, p.files, p.main_pdf) for p in collection.papers
    ]
    if collection.collection_files:
        groups.append((COLLECTION_ID, collection.root, collection.collection_files, None))

    all_files = [f for _, _, files, _ in groups for f in files]
    hashes = {f.abs_path: sha256_file(f.abs_path) for f in all_files}
    heavy = [f for f in all_files if f.kind in ("excel", "rdata") and not unreadable_reason(f.abs_path)]
    heavy.sort(key=lambda f: -f.size_bytes)  # biggest first: they set the critical path

    indexes: dict[str, PaperEvidenceIndex] = {}
    timings: list[dict] = []
    for var in WORKER_THREAD_VARS:
        os.environ.setdefault(var, "1")  # read by the workers' numeric libraries when they start
    with ProcessPoolExecutor(max_workers=max_workers or _default_workers()) as pool:
        futures: dict[Path, Future] = {}
        reruns: dict[Path, tuple] = {}
        for f in heavy:
            job = profile_workbook_job if f.kind == "excel" else profile_rdata_job
            args = (str(f.abs_path), f.source_path, hashes[f.abs_path], str(cache.base))
            futures[f.abs_path] = pool.submit(job, *args)
            reruns[f.abs_path] = (job, args)
        # light files first in every paper, heavy results collected last
        for pid, root, files, main_pdf in groups:
            ordered = sorted(files, key=lambda f: f.abs_path in futures)
            try:
                index = _ingest_files(pid, root, ordered, hashes, futures, main_pdf, timings, reruns)
            except Exception as exc:
                index = PaperEvidenceIndex(paper_id=pid, root_dir=str(root), main_pdf=main_pdf,
                                           warnings=[f"paper ingestion failed: {type(exc).__name__}: {exc}"])
            index.warnings.extend(archive_notes.get(pid, []))
            # restore discovery order of files for stable output
            index.files.sort(key=lambda s: [f.source_path for f in files].index(s.source_path))
            indexes[pid] = index

    evidence_dir = out / "evidence"
    for index in indexes.values():
        save_index(index, evidence_dir)
    report = {
        "input_dir": str(collection.root),
        "papers": [p.paper_id for p in collection.papers],
        "n_files": len(all_files),
        "n_anchors": {pid: len(idx.anchors) for pid, idx in indexes.items()},
        "warnings": {pid: idx.warnings for pid, idx in indexes.items() if idx.warnings},
        "unreadable": {pid: u for pid, idx in indexes.items() if (u := unreadable_files(idx))},
        "timings": timings,
        "wall_seconds": round(time.perf_counter() - started, 2),
    }
    write_json(evidence_dir / "_ingest_report.json", report)
    return IngestResult(collection, indexes, EvidenceStore(indexes, cache), report)
