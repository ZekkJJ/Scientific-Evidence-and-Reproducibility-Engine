"""Dynamic discovery of paper folders and their files. Nothing here knows any paper by name.

A paper folder is a directory that directly contains at least one PDF and is not itself a
known sub-folder (supplements/, data/, code/, ...). Files sitting directly in the collection
root (README.md, sources.csv) are collection-level files.

The input may be a collection (one folder per paper) or a single paper folder (paper.pdf, README.md,
data/, supplements/). See `is_paper_folder` for how the two are told apart.

Kinds: 'csv' is any delimited or record table read row by row with source lines (.csv/.tsv, and .txt/.dat/
.json/.jsonl files whose content is clearly a table, see `formats.refine_kind`); 'rdata' is any binary
data-frame file read into pandas frames in the worker pool (R .rda/.rds, Stata .dta, SPSS .sav, Parquet,
Feather); 'code' files are indexed statically wherever they sit and are never executed.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from reviewer.ingestion.formats import refine_kind

FileKind = Literal["main_pdf", "supplement_pdf", "csv", "excel", "rdata", "doc", "code", "image", "other"]

COLLECTION_ID = "_collection"

# Folder names that hold parts of a paper, never a paper of their own.
PART_DIRS = {
    "supplements", "supplement", "supplementary", "supp", "si", "data", "code", "scripts", "src",
    "figures", "figs", "images", "notebooks", "docs", "bioconductor_documentation",
}
IGNORED_NAMES = {".ds_store", "thumbs.db", "__macosx", ".git", "__pycache__", ".ipynb_checkpoints"}
MAIN_PDF_NAMES = ("paper.pdf", "main.pdf", "manuscript.pdf", "article.pdf")
NOT_MAIN_HINTS = ("supp", "correction", "erratum", "corrigendum", "reporting", "appendix", "retraction")

EXT_KIND: dict[str, FileKind] = {
    ".csv": "csv", ".tsv": "csv",
    ".xlsx": "excel", ".xlsm": "excel", ".xls": "excel",
    ".rda": "rdata", ".rdata": "rdata", ".rds": "rdata",
    ".dta": "rdata", ".sav": "rdata", ".zsav": "rdata", ".por": "rdata",
    ".parquet": "rdata", ".pq": "rdata", ".feather": "rdata",
    ".md": "doc", ".txt": "doc", ".rd": "doc", ".rst": "doc", ".json": "doc", ".jsonl": "doc", ".ndjson": "doc",
    ".yaml": "doc", ".yml": "doc", ".tex": "doc", ".html": "doc", ".xml": "doc",
    ".py": "code", ".r": "code", ".ipynb": "code", ".rmd": "code", ".qmd": "code", ".m": "code", ".jl": "code",
    ".sh": "code", ".bash": "code", ".do": "code", ".ado": "code", ".sas": "code", ".sps": "code", ".sql": "code",
    ".stan": "code", ".c": "code", ".h": "code", ".cpp": "code", ".cc": "code", ".cxx": "code", ".hpp": "code",
    ".java": "code", ".f": "code", ".f90": "code",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".tif": "image", ".tiff": "image", ".gif": "image",
}
EXTENSIONLESS_DOCS = {"description", "license", "licence", "readme", "namespace", "citation", "news"}


@dataclass(frozen=True)
class DiscoveredFile:
    source_path: str  # relative to the paper folder, forward slashes
    abs_path: Path
    kind: FileKind
    size_bytes: int
    in_archive: bool = False  # extracted from a .zip the folder supplies (see ingestion/archives.py)


@dataclass
class Paper:
    paper_id: str
    root: Path
    main_pdf: str | None
    files: list[DiscoveredFile] = field(default_factory=list)

    def by_kind(self, *kinds: FileKind) -> list[DiscoveredFile]:
        return [f for f in self.files if f.kind in kinds]


@dataclass
class Collection:
    root: Path
    papers: list[Paper]
    collection_files: list[DiscoveredFile]


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def _ignored(path: Path) -> bool:
    return path.name.lower() in IGNORED_NAMES or path.name.startswith(".")


def classify(rel_path: str) -> FileKind:
    name = rel_path.rsplit("/", 1)[-1]
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if suffix == ".pdf":
        return "supplement_pdf"
    if not suffix and name.lower() in EXTENSIONLESS_DOCS:
        return "doc"
    return EXT_KIND.get(suffix, "other")


def classify_file(abs_path: Path, rel_path: str) -> FileKind:
    """`classify` by extension, then by content for .txt/.dat/.json/.jsonl (a clear table becomes 'csv')."""
    return refine_kind(abs_path, classify(rel_path))  # type: ignore[return-value]


def _direct_pdfs(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() == ".pdf" and not _ignored(p))


def choose_main_pdf(paper_dir: Path) -> Path | None:
    pdfs = _direct_pdfs(paper_dir)
    if not pdfs:
        return None
    for preferred in MAIN_PDF_NAMES:
        for pdf in pdfs:
            if pdf.name.lower() == preferred:
                return pdf
    candidates = [p for p in pdfs if not any(h in p.name.lower() for h in NOT_MAIN_HINTS)] or pdfs
    return max(candidates, key=lambda p: p.stat().st_size)


def _walk_files(root: Path) -> list[Path]:
    out: list[Path] = []
    stack = [root]
    while stack:
        current = stack.pop()
        for child in sorted(current.iterdir()):
            if _ignored(child):
                continue
            if child.is_dir():
                stack.append(child)
            elif child.is_file():
                out.append(child)
    return sorted(out)


def build_paper(paper_dir: Path, paper_id: str) -> Paper:
    main = choose_main_pdf(paper_dir)
    files: list[DiscoveredFile] = []
    for abs_path in _walk_files(paper_dir):
        rel = abs_path.relative_to(paper_dir).as_posix()
        kind: FileKind = "main_pdf" if main is not None and abs_path == main else classify_file(abs_path, rel)
        files.append(DiscoveredFile(rel, abs_path, kind, abs_path.stat().st_size))
    return Paper(paper_id=paper_id, root=paper_dir, main_pdf=main.relative_to(paper_dir).as_posix() if main else None, files=files)


def _find_paper_dirs(root: Path, max_depth: int = 4) -> list[Path]:
    found: list[Path] = []
    frontier = [(root, 0)]
    while frontier:
        directory, depth = frontier.pop(0)
        for child in sorted(directory.iterdir()):
            if not child.is_dir() or _ignored(child) or child.name.lower() in PART_DIRS:
                continue
            if _direct_pdfs(child):
                found.append(child)
            elif depth + 1 < max_depth:
                frontier.append((child, depth + 1))
    return found


def _has_conventional_main(directory: Path) -> bool:
    return any(p.name.lower() in MAIN_PDF_NAMES for p in _direct_pdfs(directory))


def is_paper_folder(root: Path, candidates: list[Path] | None = None) -> bool:
    """True when `root` is itself one paper rather than a collection of paper folders.

    It must hold a PDF directly. Then it is a paper if that PDF has a conventional main name
    (paper.pdf, manuscript.pdf, ...), or if no sub-folder looks like a paper of its own: none holds
    a conventionally named main PDF and at most one holds any PDF (a single supplement folder whose
    name is not in PART_DIRS, e.g. supplementary_materials/, is part of the paper, not a paper).
    """
    if not _direct_pdfs(root):
        return False
    if _has_conventional_main(root):
        return True
    candidates = _find_paper_dirs(root) if candidates is None else candidates
    return len(candidates) <= 1 and not any(_has_conventional_main(c) for c in candidates)


def discover(input_dir: str | Path) -> Collection:
    """Find every paper folder under input_dir, or treat input_dir as one paper (see `is_paper_folder`)."""
    root = Path(input_dir).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"input directory not found: {root}")

    paper_dirs = _find_paper_dirs(root)
    if is_paper_folder(root, paper_dirs):
        return Collection(root=root, papers=[build_paper(root, root.name)], collection_files=[])

    papers: list[Paper] = []
    used: dict[str, int] = {}
    for directory in paper_dirs:
        pid = directory.name
        if pid in used:  # same folder name at two depths: keep IDs unique and deterministic
            used[pid] += 1
            pid = f"{pid}__{used[pid]}"
        else:
            used[pid] = 1
        papers.append(build_paper(directory, pid))

    collection_files = [
        DiscoveredFile(p.name, p, classify_file(p, p.name), p.stat().st_size)
        for p in sorted(root.iterdir())
        if p.is_file() and not _ignored(p)
    ]
    return Collection(root=root, papers=papers, collection_files=collection_files)
