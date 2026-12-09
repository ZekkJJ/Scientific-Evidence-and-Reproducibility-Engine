"""Load any table-like anchor (sheet, CSV, R data frame, cell range) as one Table type.

Operators, the SIR validator and the comparator all read data through this module, so a
column reference or filter means the same thing everywhere. Columns are referenced by header
text, by 'group / header' when a header repeats under several column groups, or by spreadsheet
letter (e.g. 'Y' or 'col:Y'). Qualified values ('*715.308' below the detection limit, 'NA')
are converted under an explicit QualifierPolicy and every conversion is counted.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

from reviewer.evidence.models import column_letter
from reviewer.evidence.store import EvidenceStore
from reviewer.ingestion.table_loader import qualify, read_csv_rows

QualifierPolicy = Literal["exclude_qualified", "use_reported_limit", "fail_on_qualified"]
QUALIFIER_POLICIES: tuple[str, ...] = ("exclude_qualified", "use_reported_limit", "fail_on_qualified")
CENSORED = ("below_detection_limit", "above_detection_limit", "footnoted", "other")

_LETTER = re.compile(r"^(?:col:)?([A-Z]{1,3})$")
_RANGE = re.compile(r"^([A-Z]{1,3})([1-9][0-9]*):([A-Z]{1,3})([1-9][0-9]*)$")


class TableError(ValueError):
    """A table, column or value reference that does not exist or cannot be read."""


class QualifiedValueError(TableError):
    """A qualified value met under policy 'fail_on_qualified'."""


@dataclass(frozen=True)
class Column:
    index: int
    letter: str
    header: str
    group: str | None
    key: str  # unique name inside the DataFrame

    def label(self) -> str:
        head = self.header or "(blank header)"
        return f"{self.letter}: {self.group + ' / ' if self.group else ''}{head}"


@dataclass
class Table:
    anchor_id: str
    kind: Literal["sheet", "csv", "rdata", "range"]
    df: pd.DataFrame  # raw source values, one DataFrame column per Column.key
    columns: list[Column]
    row_numbers: list[int]  # 1-based source row (sheet row, CSV line, R row) of each df row
    legend: dict[str, str] = field(default_factory=dict)  # qualifier symbol -> qualifier
    legend_cells: dict[str, str] = field(default_factory=dict)  # qualifier symbol -> defining cell

    # ------------------------------------------------------------ columns

    def resolve(self, ref: str) -> Column:
        if not isinstance(ref, str) or not ref.strip():
            raise TableError("empty column reference")
        ref = ref.strip()
        m = _LETTER.match(ref)
        exact = [c for c in self.columns if c.header.strip() == ref]
        if m and (ref.startswith("col:") or not exact):
            hit = [c for c in self.columns if c.letter == m.group(1)]
            if hit:
                return hit[0]
        if len(exact) == 1:
            return exact[0]
        folded = [c for c in self.columns if _fold(c.header) == _fold(ref)]
        if len(folded) == 1:
            return folded[0]
        labelled = _LABELLED.match(ref)
        if labelled:
            # the label this module prints in schemas ('B: Brenner gradient', 'C: Group / Mean'): the letter fixes the
            # column, which is the only way to name one of several columns that share a header
            letter, name = labelled.group(1), _fold(labelled.group(2))
            hit = [c for c in self.columns if c.letter == letter
                   and name in (_fold(c.header), _fold(c.label().split(": ", 1)[1]), _unmarked(c.header))]
            if len(hit) == 1:
                return hit[0]
        marked = [c for c in self.columns if _unmarked(c.header) and _unmarked(c.header) == _unmarked(ref)]
        if len(marked) == 1:
            # the same header without its footnote mark ('Mutation identified in tumor tissue*')
            return marked[0]
        for sep in (" / ", " | ", "::"):
            if sep in ref:
                group, _, header = ref.rpartition(sep)
                hit = [c for c in self.columns if c.group and _fold(c.group) == _fold(group) and _fold(c.header) == _fold(header)]
                if len(hit) == 1:
                    return hit[0]
        many = exact or folded
        if many:
            raise TableError(f"column {ref!r} is ambiguous in {self.anchor_id}; use one of: " + "; ".join(c.label() for c in many))
        raise TableError(f"no column {ref!r} in {self.anchor_id}; columns are: " + "; ".join(c.label() for c in self.columns[:80]))

    def series(self, ref: str) -> pd.Series:
        return self.df[self.resolve(ref).key]

    def distinct_values(self, ref: str, limit: int = 25) -> list[str]:
        s = self.series(ref)
        vals = s.dropna().astype(str).str.strip()
        vals = vals[vals != ""]
        return [str(v) for v in vals.value_counts().index[:limit]]

    # ------------------------------------------------------------ numbers

    def numeric(self, ref: str, policy: QualifierPolicy | None, mask: np.ndarray | None = None) -> tuple[np.ndarray, dict[str, int]]:
        """Column as floats (NaN = excluded) plus counts of each qualifier met."""
        s = self.series(ref)
        if mask is not None:
            s = s[mask]
        return to_numeric(s, self.legend, policy)


def _fold(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s)).strip().casefold()


_LABELLED = re.compile(r"^([A-Z]{1,3}):\s+(.+)$")
_FOOTNOTE_MARKS = re.compile(r"[\s*†‡§¶¹²³⁰-₟ᵃ-ᵛ]+$")


def _unmarked(s: Any) -> str:
    """A header without trailing footnote marks (*, daggers, section signs, superscripts), folded."""
    return _fold(_FOOTNOTE_MARKS.sub("", str(s)))


def to_numeric(s: pd.Series, legend: dict[str, str], policy: QualifierPolicy | None) -> tuple[np.ndarray, dict[str, int]]:
    counts = {"exact": 0, "not_available": 0, "text": 0, "blank": 0}
    if pd.api.types.is_numeric_dtype(s.dtype) and not pd.api.types.is_bool_dtype(s.dtype):
        out = s.to_numpy(dtype=float, na_value=np.nan)
        n_nan = int(np.isnan(out).sum())
        counts["exact"] = len(out) - n_nan
        counts["not_available"] = n_nan
        return out, counts
    out = np.full(len(s), np.nan)
    for i, v in enumerate(s.tolist()):
        if v is None or (isinstance(v, float) and v != v) or (isinstance(v, str) and not v.strip()):
            counts["blank"] += 1
            continue
        num, q = qualify(v, legend)
        if q is None:
            counts["text"] += 1
            continue
        counts[q] = counts.get(q, 0) + 1
        if q == "exact":
            out[i] = num
        elif q == "not_available" or num is None:
            continue
        elif policy == "use_reported_limit":
            out[i] = num
        elif policy == "fail_on_qualified":
            raise QualifiedValueError(f"qualified value {v!r} ({q}) met under policy 'fail_on_qualified'")
        elif policy is None:
            raise TableError(f"column holds qualified values ({q}, e.g. {v!r}); the test must set a qualifier_policy")
        # exclude_qualified: leave NaN
    return out, counts


_PLAIN_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def canonical_number(text: str) -> str | None:
    """One spelling per number for matching: '1.000000000000000000e+02', '100.0' and '100' are all '100' (files
    written by numpy.savetxt and similar tools print every value in scientific notation). None for anything else."""
    t = text.strip()
    if not _PLAIN_NUMBER.fullmatch(t):
        return None
    f = float(t)
    if not math.isfinite(f):
        return None
    return str(int(f)) if f.is_integer() and abs(f) < 1e15 else repr(f)


def norm_text(v: Any) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    text = re.sub(r"\s+", " ", str(v)).strip().casefold()
    return canonical_number(text) or text


MIN_PREFIX = 8  # a shorter prefix names too little of a label to pick one row by it


def row_mask(series: pd.Series, wanted: Any) -> np.ndarray:
    """Rows whose cell text equals `wanted` (case and spacing ignored). When none does, a selector that was shortened
    (labels are shown to the model cut at a fixed length, marked with '...') still names its row if it is the start of
    exactly one row's label; an ambiguous prefix selects nothing, so the caller reports it."""
    cells = series.map(norm_text)
    target = norm_text(wanted)
    exact = (cells == target).to_numpy()
    if exact.any():
        return exact
    stem = re.sub(r"(?:…|\.{3})\s*$", "", target).strip()
    if len(stem) < MIN_PREFIX:
        return exact
    prefix = cells.map(lambda c: c.startswith(stem)).to_numpy()
    return prefix if int(prefix.sum()) == 1 else exact


# ------------------------------------------------------------ loading


def load_table(store: EvidenceStore, anchor_id: str) -> Table:
    paper_id, sep, rest = anchor_id.partition(":")
    index = store.indexes.get(paper_id)
    if not sep or index is None:
        raise TableError(f"unknown paper in anchor {anchor_id!r}")
    source = store._match_file(index, rest + ":") or next((f for f in index.files if f.source_path == rest), None)
    if source is None:
        raise TableError(f"no source file for anchor {anchor_id!r}")
    locator = rest[len(source.source_path) + 1:]
    if source.kind == "excel":
        sheet, bang, cells = locator.rpartition("!")
        if bang:
            return _load_range(store, index.paper_id, source, sheet, cells, anchor_id)
        return _load_sheet(store, index, source, locator, anchor_id)
    if source.kind == "csv":
        if locator:
            raise TableError(f"cite the whole CSV file ({paper_id}:{source.source_path}) as a table, not {anchor_id!r}")
        return _load_csv(store, index, source, anchor_id)
    if source.kind == "rdata":
        obj, _, slice_ = locator.partition(":")
        if not obj or slice_:
            raise TableError(f"cite an R object as {paper_id}:{source.source_path}:<object>, not {anchor_id!r}")
        return _load_rdata(store, index, source, obj, anchor_id)
    raise TableError(f"{anchor_id!r} is a {source.kind} file, not a table")


def _columns_from_grid(grid: list[list[Any]], header_row: int | None, group_rows: list[int], n_cols: int) -> list[Column]:
    cols: list[Column] = []
    current: dict[int, Any] = {}
    seen: dict[str, int] = {}
    for c in range(n_cols):
        header = ""
        if header_row:
            row = grid[header_row - 1]
            header = "" if c >= len(row) or row[c] is None else str(row[c]).strip()
        group = None
        for g in group_rows:
            row = grid[g - 1]
            v = row[c] if c < len(row) else None
            if v is not None and str(v).strip():
                current[g] = str(v).strip()
            group = current.get(g, group)
        letter = column_letter(c)
        base = header or letter
        key = base if base not in seen else f"{base} [{letter}]"
        seen[base] = seen.get(base, 0) + 1
        cols.append(Column(index=c, letter=letter, header=header, group=group, key=key))
    return cols


def _frame(rows: list[list[Any]], columns: list[Column]) -> pd.DataFrame:
    width = len(columns)
    data = [list(r[:width]) + [None] * (width - len(r)) for r in rows]
    return pd.DataFrame(data, columns=[c.key for c in columns], dtype=object)


def _legend(loc: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    legend = {lc["symbol"]: lc["qualifier"] for lc in loc.get("qualifier_legend", [])}
    cells = {lc["symbol"]: lc["cell"] for lc in loc.get("qualifier_legend", [])}
    return legend, cells


def _load_sheet(store, index, source, sheet, anchor_id) -> Table:
    meta = index.get(anchor_id)
    if meta is None or meta.source_type != "excel_sheet":
        raise TableError(f"no sheet anchor {anchor_id!r}")
    loc = meta.location
    grid = store.cache.load("grid", source.sha256)[sheet]
    ds, de = loc.get("data_start_row"), loc.get("data_end_row")
    if not ds or not de:
        raise TableError(f"sheet {sheet!r} has no data region")
    n_cols = max((len(r) for r in grid), default=0)
    columns = _columns_from_grid(grid, loc.get("header_row"), loc.get("group_header_rows", []), n_cols)
    rows, numbers = [], []
    for r in range(ds - 1, de):
        row = grid[r]
        if any(v is not None and str(v).strip() for v in row):
            rows.append(row)
            numbers.append(r + 1)
    legend, cells = _legend(loc)
    return Table(anchor_id, "sheet", _frame(rows, columns), columns, numbers, legend, cells)


def _load_range(store, paper_id, source, sheet, cells, anchor_id) -> Table:
    m = _RANGE.match(cells)
    if not m:
        raise TableError(f"{anchor_id!r} is a single cell; tables need a sheet or a range")
    from reviewer.evidence.store import _col_index

    r0, r1 = int(m.group(2)) - 1, int(m.group(4)) - 1
    c0, c1 = _col_index(m.group(1)), _col_index(m.group(3))
    grid = store.cache.load("grid", source.sha256)[sheet]
    if r1 >= len(grid) or r1 < r0 or c1 < c0:
        raise TableError(f"range {anchor_id!r} is outside the sheet")
    columns = [Column(index=c, letter=column_letter(c), header="", group=None, key=column_letter(c)) for c in range(c0, c1 + 1)]
    rows = [[(grid[r][c] if c < len(grid[r]) else None) for c in range(c0, c1 + 1)] for r in range(r0, r1 + 1)]
    sheet_meta = store.indexes[paper_id].get(f"{paper_id}:{source.source_path}:{sheet}")
    legend, lcells = _legend(sheet_meta.location if sheet_meta else {})
    return Table(anchor_id, "range", _frame(rows, columns), columns, list(range(r0 + 1, r1 + 2)), legend, lcells)


def _load_csv(store, index, source, anchor_id) -> Table:
    meta = index.get(anchor_id)
    loc = meta.location if meta else {}
    records, _ = read_csv_rows(source.on_disk(index.root_dir))
    grid = [row for _, row in records]
    lines = [ln for ln, _ in records]
    header_row = loc.get("header_row") or 1
    ds = loc.get("data_start_row") or header_row + 1
    de = loc.get("data_end_row") or len(grid)
    n_cols = max((len(r) for r in grid), default=0)
    columns = _columns_from_grid(grid, header_row, loc.get("group_header_rows", []), n_cols)
    rows, numbers = [], []
    for r in range(ds - 1, min(de, len(grid))):
        if any(str(v).strip() for v in grid[r]):
            rows.append(grid[r])
            numbers.append(lines[r])
    legend, cells = _legend(loc)
    return Table(anchor_id, "csv", _frame(rows, columns), columns, numbers, legend, cells)


def _load_rdata(store, index, source, obj, anchor_id) -> Table:
    frames = store.cache.load("frames", source.sha256)
    if obj not in frames:
        raise TableError(f"no object {obj!r} in {source.source_path}")
    df = frames[obj]
    if isinstance(df, pd.Series):
        df = df.to_frame(name=df.name or obj)
    if not isinstance(df, pd.DataFrame):
        raise TableError(f"R object {obj!r} is a {type(df).__name__}, not a data frame")
    df = df.reset_index(drop=False) if not isinstance(df.index, pd.RangeIndex) else df.reset_index(drop=True)
    columns = [Column(index=i, letter=column_letter(i), header=str(c), group=None, key=str(c)) for i, c in enumerate(df.columns)]
    df = df.copy()
    df.columns = [c.key for c in columns]
    return Table(anchor_id, "rdata", df, columns, list(range(1, len(df) + 1)))


def cell_value(store: EvidenceStore, anchor_id: str) -> tuple[Any, str]:
    """Raw value of one spreadsheet cell anchor and its sheet's qualifier legend context."""
    anchor = store.resolve(anchor_id)
    if anchor is None or anchor.source_type != "excel_cell":
        raise TableError(f"{anchor_id!r} is not a spreadsheet cell anchor")
    values = anchor.location["values"]
    if len(values) != 1 or len(values[0]) != 1:
        raise TableError(f"{anchor_id!r} is a range; a single cell is needed")
    return values[0][0], anchor.anchor_id


def cells_printing(table: Table, value: float, unit: str = "raw", text: str = "") -> list[tuple[int, Column]]:
    """Every data cell of `table` that holds `value` (a percent also as its proportion): numeric cells by value,
    text cells ('0.50 +/- 0.06') when the printed number appears in them. Rows are df row positions, in order."""
    from reviewer.textnorm import normalize, number_printed_in

    targets = [value] + ([value / 100.0] if unit == "percent" else [])
    token = next((m.group(0) for m in re.finditer(r"\d+(?:\.\d+)?", normalize(text or ""))), None)
    hits: list[tuple[int, Column]] = []
    for col in table.columns:
        series = table.df[col.key]
        numbers = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
        mask = np.zeros(len(series), dtype=bool)
        for t in targets:
            mask |= np.isclose(numbers, t, rtol=1e-9, atol=1e-12)
        if token is not None:  # pre-filter text cells on the printed digits, then check exactly
            texty = np.isnan(numbers) & series.notna().to_numpy()
            if texty.any():
                cand = series[texty].astype(str)
                for idx in cand.index[cand.str.contains(re.escape(token), regex=True)]:
                    if number_printed_in(value, str(series.loc[idx]), text or None):
                        mask[series.index.get_loc(idx)] = True
        hits.extend((int(i), col) for i in np.flatnonzero(mask))
    return sorted(hits, key=lambda h: (h[0], h[1].index))


def cell_anchor_of(table: Table, row: int, col: Column) -> str | None:
    """The finest citable anchor of one data cell: a sheet cell, or the CSV line; None for R data frames."""
    n = table.row_numbers[row]
    if table.kind == "sheet":
        return f"{table.anchor_id}!{col.letter}{n}"
    if table.kind == "csv":
        return f"{table.anchor_id}:L{n}"
    return None


def cell_labels(store: EvidenceStore, cell_anchor: str) -> dict[str, str]:
    """What a sheet or CSV cell is: its column header and its row label (the first text cell to its left)."""
    anchor = store.resolve(cell_anchor)
    if anchor is None or anchor.source_type != "excel_cell" or anchor.location.get("start") != anchor.location.get("end"):
        return {}
    from reviewer.evidence.store import _parse_cell

    rc = _parse_cell(str(anchor.location.get("start", "")))
    if rc is None:
        return {}
    r, c = rc
    paper_id = anchor.paper_id
    index = store.indexes.get(paper_id)
    source = next((f for f in index.files if f.source_path == anchor.source_path), None) if index else None
    if source is None:
        return {}
    try:
        if source.kind == "csv":
            rows = [cells for _, cells in read_csv_rows(source.on_disk(index.root_dir))[0]]
            meta = index.get(f"{paper_id}:{source.source_path}")
        else:
            sheet = anchor.location.get("sheet")
            rows = store.cache.load("grid", source.sha256)[sheet]
            meta = index.get(f"{paper_id}:{source.source_path}:{sheet}")
    except (KeyError, FileNotFoundError, ValueError):
        return {}
    header_row = (meta.location.get("header_row") if meta else None) or None
    out: dict[str, str] = {}
    if header_row and header_row - 1 < len(rows) and c < len(rows[header_row - 1]):
        h = rows[header_row - 1][c]
        if h is not None and str(h).strip():
            out["column_header"] = str(h).strip()[:80]
    if r < len(rows):
        for v in rows[r][:c]:
            if v is not None and str(v).strip() and pd.isna(pd.to_numeric(str(v).strip(), errors="coerce")):
                out["row_label"] = str(v).strip()[:80]
                break
    return out


def sheet_legend(store: EvidenceStore, cell_anchor: str) -> dict[str, str]:
    paper_id, _, rest = cell_anchor.partition(":")
    sheet_anchor = cell_anchor.rpartition("!")[0]
    meta = store.indexes[paper_id].get(sheet_anchor) if paper_id in store.indexes else None
    return _legend(meta.location)[0] if meta else {}
