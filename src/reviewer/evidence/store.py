"""Persisted evidence indexes and the anchor resolver.

Pages, sheets, CSV records and R objects are materialized as anchors. Individual spreadsheet
cells, CSV cells ('<paper>:<file>.csv!E3', record 3 of column E), text/code lines and R data slices
are resolved on demand from the per-run cache or the source file, so a 2.6-million-cell workbook
never has to become 2.6 million anchor objects.
The citation linker calls `resolve()`: an ID that does not resolve does not exist.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from reviewer.evidence.models import EvidenceAnchor, PaperEvidenceIndex, SourceFile, cell_ref
from reviewer.ingestion.cache import RunCache
from reviewer.ingestion.text_loader import read_text_lines

_CELL = re.compile(r"^([A-Z]{1,3})([1-9][0-9]*)$")
_LINES = re.compile(r"^L([1-9][0-9]*)(?:-L([1-9][0-9]*))?$")
MAX_RANGE_CELLS = 200
NON_INDEX_FILES = {"_ingest_report.json"}

FILE_SOURCE_TYPE = {
    "main_pdf": "pdf_text", "supplement_pdf": "supplement_pdf", "csv": "csv", "excel": "excel_sheet",
    "rdata": "rdata_object", "doc": "doc_text", "code": "code_line", "image": "doc_text", "other": "doc_text",
}


def save_index(index: PaperEvidenceIndex, evidence_dir: Path) -> Path:
    evidence_dir.mkdir(parents=True, exist_ok=True)
    path = evidence_dir / f"{index.paper_id}.json"
    path.write_text(index.model_dump_json(indent=1), encoding="utf-8")
    return path


def load_index(path: Path) -> PaperEvidenceIndex:
    return PaperEvidenceIndex.model_validate_json(path.read_text(encoding="utf-8"))


def _col_index(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _parse_cell(ref: str) -> tuple[int, int] | None:
    m = _CELL.match(ref)
    return (int(m.group(2)) - 1, _col_index(m.group(1))) if m else None


class EvidenceStore:
    def __init__(self, indexes: dict[str, PaperEvidenceIndex], cache: RunCache):
        self.indexes = indexes
        self.cache = cache
        self._materialized = {a.anchor_id: a for idx in indexes.values() for a in idx.anchors}
        self._lines: dict[str, list[str]] = {}
        self._records: dict[str, list[tuple[int, list[Any]]]] = {}

    @classmethod
    def load(cls, output_dir: Path) -> "EvidenceStore":
        evidence_dir = output_dir / "evidence"
        indexes = {}
        for path in sorted(evidence_dir.glob("*.json")):
            if path.name in NON_INDEX_FILES:
                continue
            idx = load_index(path)
            indexes[idx.paper_id] = idx
        return cls(indexes, RunCache(output_dir / ".cache"))

    # ------------------------------------------------------------ resolution

    def resolve(self, anchor_id: str) -> EvidenceAnchor | None:
        if anchor_id in self._materialized:
            return self._materialized[anchor_id]
        paper_id, sep, rest = anchor_id.partition(":")
        index = self.indexes.get(paper_id)
        if not sep or index is None:
            return None
        source = self._match_file(index, rest)
        if source is None:
            return None
        locator = rest[len(source.source_path) + 1:]
        try:
            if source.kind == "csv" and rest[len(source.source_path)] == "!":
                return self._resolve_csv_cell(index, source, locator, anchor_id)
            if source.kind == "excel":
                return self._resolve_cells(index, source, locator, anchor_id)
            if source.kind in ("csv", "doc", "code"):
                return self._resolve_lines(index, source, locator, anchor_id)
            if source.kind == "rdata":
                return self._resolve_rdata(index, source, locator, anchor_id)
        except (KeyError, IndexError, FileNotFoundError, ValueError):
            return None
        return None

    def exists(self, anchor_id: str) -> bool:
        return self.resolve(anchor_id) is not None

    @staticmethod
    def _match_file(index: PaperEvidenceIndex, rest: str) -> SourceFile | None:
        best = None
        for f in index.files:
            hit = rest.startswith(f.source_path + ":") or (f.kind == "csv" and rest.startswith(f.source_path + "!"))
            if hit and (best is None or len(f.source_path) > len(best.source_path)):
                best = f
        return best

    def _anchor(self, index, source, anchor_id, source_type, location, excerpt) -> EvidenceAnchor:
        return EvidenceAnchor(
            anchor_id=anchor_id, paper_id=index.paper_id, source_path=source.source_path,
            source_type=source_type, location=location, content_excerpt=excerpt, sha256=source.sha256,
        )

    def _resolve_cells(self, index, source, locator, anchor_id):
        sheet, bang, cells = locator.rpartition("!")
        if not bang:
            return None
        grid = self.cache.load("grid", source.sha256)[sheet]
        start, _, end = cells.partition(":")
        a = _parse_cell(start)
        b = _parse_cell(end) if end else a
        if a is None or b is None or b[0] < a[0] or b[1] < a[1]:
            return None
        if (b[0] - a[0] + 1) * (b[1] - a[1] + 1) > MAX_RANGE_CELLS:
            return None
        if b[0] >= len(grid):
            return None
        values = []
        for r in range(a[0], b[0] + 1):
            row = grid[r]
            if b[1] >= len(row):
                return None
            values.append([row[c] for c in range(a[1], b[1] + 1)])
        excerpt = " | ".join(str(v) for row in values for v in row)
        location = {"sheet": sheet, "start": cell_ref(*a), "end": cell_ref(*b), "values": [[str(v) for v in row] for row in values]}
        return self._anchor(index, source, anchor_id, "excel_cell", location, excerpt)

    def _resolve_csv_cell(self, index, source, locator, anchor_id):
        """One cell of a CSV table, addressed like a spreadsheet cell: E3 is column E of record 3 (the record
        numbers the data manifest shows). It resolves to the cell's raw text, so a test can read it like any cell."""
        from reviewer.ingestion.table_loader import read_csv_rows

        cell = _parse_cell(locator)
        if cell is None:
            return None
        key = f"{index.paper_id}:{source.source_path}"
        if key not in self._records:
            self._records[key] = read_csv_rows(source.on_disk(index.root_dir))[0]
        records = self._records[key]
        r, c = cell
        if r >= len(records) or c >= len(records[r][1]):
            return None
        line, cells = records[r]
        value = cells[c]
        location = {"sheet": source.source_path, "start": locator, "end": locator, "values": [[str(value)]], "line": line}
        return self._anchor(index, source, anchor_id, "excel_cell", location, str(value))

    def _file_lines(self, index, source) -> list[str]:
        key = f"{index.paper_id}:{source.source_path}"
        if key not in self._lines:
            self._lines[key] = read_text_lines(source.on_disk(index.root_dir))
        return self._lines[key]

    def _resolve_lines(self, index, source, locator, anchor_id):
        m = _LINES.match(locator)
        if not m:
            return None
        start = int(m.group(1))
        end = int(m.group(2) or start)
        lines = self._file_lines(index, source)
        if end < start or end > len(lines):
            return None
        source_type = {"csv": "csv", "code": "code_line"}.get(source.kind, "doc_text")
        excerpt = "\n".join(lines[start - 1:end])
        return self._anchor(index, source, anchor_id, source_type, {"start_line": start, "end_line": end}, excerpt)

    def _resolve_rdata(self, index, source, locator, anchor_id):
        import pandas as pd

        obj_name, _, slice_ = locator.partition(":")
        frames = self.cache.load("frames", source.sha256)
        obj = frames[obj_name]
        if not slice_:
            return None  # whole objects are materialized; reaching here means the name is unknown
        if not isinstance(obj, pd.DataFrame):
            return None
        if slice_.startswith("r") and "=" not in slice_:
            label = slice_[1:]
            hits = obj[obj.index.astype(str) == label]
        else:
            col, eq, value = slice_.partition("=")
            if not eq or col not in obj.columns:
                return None
            hits = obj[obj[col].astype(str) == value]
            if hits.empty and f"{col}__symbol" in obj.columns:
                hits = obj[obj[f"{col}__symbol"].astype(str) == value]
        if hits.empty:
            return None
        excerpt = f"{len(hits)} row(s)\n" + hits.head(10).to_string(max_colwidth=40)
        location = {"object": obj_name, "slice": slice_, "n_rows": int(len(hits))}
        return self._anchor(index, source, anchor_id, "rdata_object", location, excerpt)

    # ------------------------------------------------------------ helpers for later passes

    def grid(self, paper_id: str, source_path: str) -> dict[str, list[list[Any]]]:
        f = next(f for f in self.indexes[paper_id].files if f.source_path == source_path)
        return self.cache.load("grid", f.sha256)

    def frames(self, paper_id: str, source_path: str) -> dict[str, Any]:
        f = next(f for f in self.indexes[paper_id].files if f.source_path == source_path)
        return self.cache.load("frames", f.sha256)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=1, default=str), encoding="utf-8")
