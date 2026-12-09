"""Evidence contracts: every citable location in a paper folder becomes an EvidenceAnchor.

Anchor ID grammar (human-checkable; a judge can open the file and find the spot):

    {paper_id}:{source_path}:p{page}[:b{block}]     PDF text / vision (page is 1-based)
    {paper_id}:{source_path}:{sheet}!{cell}          one spreadsheet cell, A1 notation
    {paper_id}:{source_path}:{sheet}!{cell}:{cell}   a spreadsheet range
    {paper_id}:{source_path}:{sheet}                 a whole sheet
    {paper_id}:{source_path}:L{start}[-L{end}]       text / CSV / code lines (1-based, header = L1)
    {paper_id}:{source_path}:{object}[:{slice}]      an object inside an R data file

`paper_id` is the paper's folder name. `source_path` is relative to the paper folder and uses
forward slashes. Excel forbids ':' in sheet names, so ':' is a safe separator.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SourceType = Literal[
    "pdf_text",
    "pdf_vision",
    "supplement_pdf",
    "csv",
    "excel_cell",
    "excel_sheet",
    "rdata_object",
    "doc_text",
    "code_line",
]

Qualifier = Literal[
    "exact",
    "below_detection_limit",
    "above_detection_limit",
    "not_available",
    "footnoted",
    "other",
]

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CELL = re.compile(r"^[A-Z]{1,3}[1-9][0-9]*$")


def column_letter(index: int) -> str:
    """0-based column index -> Excel letters (0 -> A, 25 -> Z, 26 -> AA)."""
    if index < 0:
        raise ValueError("column index must be >= 0")
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def cell_ref(row: int, col: int) -> str:
    """0-based (row, col) -> A1 reference. (0, 0) -> 'A1'."""
    if row < 0:
        raise ValueError("row index must be >= 0")
    return f"{column_letter(col)}{row + 1}"


def pdf_anchor_id(paper_id: str, source_path: str, page: int, block: int | None = None) -> str:
    if page < 1:
        raise ValueError("pages are 1-based")
    base = f"{paper_id}:{source_path}:p{page}"
    return base if block is None else f"{base}:b{block:02d}"


def cell_anchor_id(paper_id: str, source_path: str, sheet: str, cell: str, end_cell: str | None = None) -> str:
    for ref in (cell, end_cell):
        if ref is not None and not _CELL.match(ref):
            raise ValueError(f"not an A1 cell reference: {ref!r}")
    if ":" in sheet:
        raise ValueError("sheet names cannot contain ':'")
    rng = cell if end_cell is None else f"{cell}:{end_cell}"
    return f"{paper_id}:{source_path}:{sheet}!{rng}"


def sheet_anchor_id(paper_id: str, source_path: str, sheet: str) -> str:
    if ":" in sheet:
        raise ValueError("sheet names cannot contain ':'")
    return f"{paper_id}:{source_path}:{sheet}"


def line_anchor_id(paper_id: str, source_path: str, start: int, end: int | None = None) -> str:
    if start < 1 or (end is not None and end < start):
        raise ValueError("lines are 1-based and end >= start")
    return f"{paper_id}:{source_path}:L{start}" + ("" if end is None or end == start else f"-L{end}")


def object_anchor_id(paper_id: str, source_path: str, obj: str, slice_: str | None = None) -> str:
    return f"{paper_id}:{source_path}:{obj}" + ("" if slice_ is None else f":{slice_}")


class EvidenceAnchor(BaseModel):
    """One citable location. Built only by deterministic ingestion code, never by an LLM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    anchor_id: str
    paper_id: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    source_type: SourceType
    location: dict[str, Any] = Field(default_factory=dict)
    content_excerpt: str = ""
    sha256: str = Field(description="SHA-256 of the source file's bytes")

    @field_validator("source_path")
    @classmethod
    def _posix_relative(cls, v: str) -> str:
        if "\\" in v or v.startswith("/") or re.match(r"^[A-Za-z]:", v) or ".." in v.split("/"):
            raise ValueError("source_path must be relative to the paper folder with forward slashes")
        return v

    @field_validator("sha256")
    @classmethod
    def _hex_digest(cls, v: str) -> str:
        if not _SHA256.match(v):
            raise ValueError("sha256 must be a 64-char lowercase hex digest")
        return v

    @model_validator(mode="after")
    def _id_matches_source(self) -> "EvidenceAnchor":
        prefix = f"{self.paper_id}:{self.source_path}"
        if self.anchor_id != prefix and not self.anchor_id.startswith((prefix + ":", prefix + "!")):  # "!": a CSV cell
            raise ValueError(f"anchor_id must start with '{prefix}'")
        return self


class QualifiedCell(BaseModel):
    """A spreadsheet value with its qualifier kept, e.g. '*715.308' = below detection limit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_cell: str = Field(description="Sheet and A1 cell, e.g. 'Table S6!E5'")
    original_value: str
    numeric_value: float | None = None
    qualifier: Qualifier = "exact"
    unit: str | None = None
    qualifier_source: str | None = Field(
        default=None, description="Cell that defines the qualifier, e.g. a footnote legend"
    )

    @field_validator("source_cell")
    @classmethod
    def _sheet_bang_cell(cls, v: str) -> str:
        sheet, sep, cell = v.rpartition("!")
        if not sep or not sheet or not _CELL.match(cell):
            raise ValueError("source_cell must look like 'Sheet!A1'")
        return v

    @model_validator(mode="after")
    def _exact_needs_number(self) -> "QualifiedCell":
        if self.qualifier == "exact" and self.numeric_value is None:
            raise ValueError("an 'exact' cell must carry a numeric_value")
        return self


class SourceFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_path: str
    kind: str
    size_bytes: int = Field(ge=0)
    sha256: str
    disk_path: str | None = None  # where a member of a supplied .zip was extracted; None: root_dir / source_path

    def on_disk(self, root_dir: str) -> Path:
        return Path(self.disk_path) if self.disk_path else Path(root_dir) / self.source_path


class PaperEvidenceIndex(BaseModel):
    """Everything citable in one paper folder. Persisted as JSON by evidence/store.py."""

    model_config = ConfigDict(extra="forbid")

    paper_id: str
    root_dir: str = Field(default="", description="Absolute path of the paper folder at ingestion time")
    main_pdf: str | None = Field(default=None, description="source_path of the main paper PDF")
    files: list[SourceFile] = Field(default_factory=list)
    anchors: list[EvidenceAnchor] = Field(default_factory=list)
    qualified_cells: list[QualifiedCell] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _consistent(self) -> "PaperEvidenceIndex":
        seen: set[str] = set()
        for anchor in self.anchors:
            if anchor.paper_id != self.paper_id:
                raise ValueError(f"anchor {anchor.anchor_id} belongs to another paper")
            if anchor.anchor_id in seen:
                raise ValueError(f"duplicate anchor_id {anchor.anchor_id}")
            seen.add(anchor.anchor_id)
        return self

    def get(self, anchor_id: str) -> EvidenceAnchor | None:
        for anchor in self.anchors:
            if anchor.anchor_id == anchor_id:
                return anchor
        return None

    def has(self, anchor_id: str) -> bool:
        return self.get(anchor_id) is not None
