"""Coordinate-preserving profiling of spreadsheets and CSV files.

- calamine with skip_empty_area=False, so grid[r][c] is always absolute cell (r+1, column c):
  a citation like 'Summary!A2' never drifts to 'A1' when a sheet starts on row 2.
- Head and tail rows are inspected for titles, multi-row headers and footnote legends; values
  such as '*715.308' keep their qualifier (below detection limit) instead of becoming bare floats.
- Workbook jobs run in a worker process; the full grid goes to the per-run cache and only a
  small JSON-safe profile comes back.
- Regression-table cells keep their decoration: '0.123***' and '(0.045)' / '[0.03]' are read as numbers
  and the stars or brackets are kept as an annotation (see `parse_cell`). When the table's own legend
  says the stars mark significance levels, starred and bracketed numbers are exact values; without such
  a legend stars stay 'footnoted' and bracketed numbers 'other' (they may be standard errors, intervals or
  accounting negatives), so a test must choose a qualifier policy before using them.
"""

from __future__ import annotations

import csv
import datetime as _dt
import io
import re
import time
from pathlib import Path
from typing import Any

from reviewer.evidence.models import cell_ref, column_letter

MERGED_CELL_MAX_BYTES = 1_000_000
HEAD_SCAN_ROWS = 60
MAX_PROFILE_ROWS_INLINE = 200   # small tables are copied whole into the profile
EXAMPLES_PER_QUALIFIER = 3

NA_TOKENS = {"na", "n/a", "n.a.", "n.a", "nan", "nd", "n.d.", "null", "none", "missing", "not available", "-", "—", "–", "."}
_SYMBOLS = r"\*{1,3}|†|‡|§|#"
_NUMBER = re.compile(
    rf"^(?P<pre>{_SYMBOLS}|<=|>=|<|>|≤|≥)?\s*(?P<num>[-+−]?(?:(?:\d{{1,3}}(?:,\d{{3}})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?)\s*(?P<post>{_SYMBOLS}|%)?$"
)
_PLAIN_START = frozenset("0123456789-+.")
_LEGEND = re.compile(rf"^\s*(?P<sym>{_SYMBOLS}|NA|N/A|n\.a\.|ND|n\.d\.)\s*[:=\-–]?\s*(?P<text>\S.{{2,}})$")


# ---------------------------------------------------------------- qualifiers

SIGNIFICANCE = "significance"  # legend meaning: the symbol marks a significance level, not a censored value
_SIG_BODY = re.compile(r"\bp\s*(?:-?\s*value)?\s*(?:<|≤|<=|=)\s*0?\.\d|signific|\d+(?:\.\d+)?\s*%\s*level", re.I)
_SIG_ITEM = re.compile(
    r"(?P<sym>\*{1,3}|†|‡)\s*[:=]?\s*(?P<what>(?:p\s*(?:-?\s*value)?\s*(?:<|≤|<=)\s*(?:0?\.\d+|\d+(?:\.\d+)?\s*%))"
    r"|(?:(?:(?:significant|significance)\s+)?(?:at\s+)?(?:the\s+)?\d+(?:\.\d+)?\s*%(?:\s*level)?))",
    re.I,
)
_BRACKETED = re.compile(r"^(?P<open>[(\[])\s*(?P<inner>[^()\[\]]+?)\s*(?P<close>[)\]])\s*(?P<stars>\*{1,3})?$")


def parse_significance_legend(text: str) -> dict[str, str]:
    """'* p<0.10, ** p<0.05, *** p<0.01' -> {'*': 'p<0.10', '**': 'p<0.05', '***': 'p<0.01'} (empty if not a legend)."""
    if not isinstance(text, str) or not _SIG_BODY.search(text):
        return {}
    out: dict[str, str] = {}
    for m in _SIG_ITEM.finditer(text):
        out.setdefault(m.group("sym"), " ".join(m.group("what").split()))
    return out


def parse_legend_line(text: str) -> tuple[str, str] | None:
    """'*Protein ... below the limit of detection' -> ('*', 'below_detection_limit')."""
    m = _LEGEND.match(text.strip())
    if not m:
        return None
    sym, body = m.group("sym"), m.group("text").lower()
    if sym.upper().replace(".", "").replace("/", "") in {"NA", "ND"}:
        return sym, "not_available"
    if _SIG_BODY.search(body) and not any(k in body for k in ("detection", "quantif", "limit of", "detect")):
        return sym, SIGNIFICANCE
    if any(k in body for k in ("below", "lower limit", "under the limit", "less than", "not detected", "undetect")):
        return sym, "below_detection_limit"
    if any(k in body for k in ("above", "upper limit", "exceed", "greater than", "saturat")):
        return sym, "above_detection_limit"
    if any(k in body for k in ("not available", "not applicable", "missing", "not measured")):
        return sym, "not_available"
    return sym, "footnoted"


def _plain(s: str, legend: dict[str, str]) -> tuple[float | None, str | None, str | None]:
    """(number, qualifier, symbol) of a stripped, non-empty cell string (the original qualify rules)."""
    if s[0] in _PLAIN_START and "_" not in s:
        try:  # plain numbers stored as text ('1.3697', '-2e-05') skip the regex
            number = float(s)
        except ValueError:
            pass
        else:
            if number == number and number not in (float("inf"), float("-inf")):
                return number, "exact", None
    if s.lower() in NA_TOKENS:
        return None, legend.get(s, "not_available"), None
    m = _NUMBER.match(s)
    if not m or not m.group("num") or not any(ch.isdigit() for ch in m.group("num")):
        return None, None, None
    number = float(m.group("num").replace(",", "").replace("−", "-"))
    symbol = m.group("pre") or (m.group("post") if m.group("post") != "%" else None)
    if symbol is None:
        return number, "exact", None
    if symbol in legend:
        q = legend[symbol]
        return number, ("exact" if q == SIGNIFICANCE else q), symbol
    if symbol in ("<", "<=", "≤", ">", ">=", "≥"):
        return number, "other", symbol  # an inequality bound (e.g. p < 0.01); keep original text
    return number, "footnoted", symbol


def parse_cell(value: Any, legend: dict[str, str] | None = None) -> tuple[float | None, str | None, str]:
    """(numeric_value, qualifier, annotation). qualifier None means 'not a numeric cell' (plain text).

    annotation keeps how the number was decorated: significance or footnote stars ('***'), and brackets
    ('()' or '[]', e.g. a standard error under a coefficient), so '(0.045)***' -> annotation '()***'.
    """
    legend = legend or {}
    if isinstance(value, bool) or value is None:
        return None, None, ""
    if isinstance(value, (int, float)):
        return float(value), "exact", ""
    if not isinstance(value, str):
        return None, None, ""
    s = value.strip()
    if not s:
        return None, None, ""
    m = _BRACKETED.match(s)
    if m and m.group("open") + m.group("close") in ("()", "[]"):
        number, q, symbol = _plain(m.group("inner"), legend)
        if number is None or (symbol and m.group("stars")):
            return None, None, ""  # '(n=12)', '[ref]', '(NA)' are text
        stars = m.group("stars") or (symbol if symbol and symbol.startswith("*") else "")
        if m.group("stars"):
            sq = legend.get(stars)
            q = "exact" if sq == SIGNIFICANCE else (sq or "footnoted")
        if q == "exact" and not any(v == SIGNIFICANCE for v in legend.values()):
            q = "other"  # a bracketed number outside a regression table: SE, interval or accounting negative?
        return number, q, m.group("open") + m.group("close") + stars
    number, q, symbol = _plain(s, legend)
    return number, q, (symbol if number is not None and symbol and symbol.startswith("*") else "")


def qualify(value: Any, legend: dict[str, str] | None = None) -> tuple[float | None, str | None]:
    """Return (numeric_value, qualifier). qualifier None means 'not a numeric cell' (plain text)."""
    number, q, _ = parse_cell(value, legend)
    return number, q


# ---------------------------------------------------------------- grid profiling

def _blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _count_nonblank(row: list[Any]) -> int:
    n = 0
    for v in row:
        if v is None or v == "" or (type(v) is str and not v.strip()):
            continue
        n += 1
    return n


def _first_nonblank_col(row: list[Any]) -> int | None:
    return next((c for c, v in enumerate(row) if not _blank(v)), None)


class _NonBlankCounts:
    def __init__(self, grid: list[list[Any]]):
        self.grid = grid
        self.cache: dict[int, int] = {}

    def __getitem__(self, r: int) -> int:
        if r not in self.cache:
            self.cache[r] = _count_nonblank(self.grid[r])
        return self.cache[r]


def _data_like(v: Any) -> bool:
    if _blank(v):
        return False
    if not isinstance(v, str):
        return True  # numbers, booleans, dates
    # bracketed numbers are not data-like here: '(1)', '(2)' label the columns of a regression table
    _, q, _ = _plain(v.strip(), {})
    return q is not None


def _jsonable(v: Any) -> Any:
    if isinstance(v, (_dt.date, _dt.datetime, _dt.time, _dt.timedelta)):
        return str(v)
    if isinstance(v, float) and v != v:  # NaN
        return None
    return v


def _short(v: Any, n: int = 60) -> Any:
    v = _jsonable(v)
    return v[:n] + "…" if isinstance(v, str) and len(v) > n else v


def detect_layout(grid: list[list[Any]]) -> dict[str, Any]:
    """Find title rows, (multi-row) header, data region and trailing footnote rows. 1-based rows."""
    n = len(grid)
    nonempty = _NonBlankCounts(grid)  # computed only for the head/tail rows actually inspected

    data_start = None
    for r in range(min(n, HEAD_SCAN_ROWS)):
        if nonempty[r] >= 2:
            ratio = sum(1 for v in grid[r] if _data_like(v)) / nonempty[r]
            if ratio >= 0.5:
                data_start = r
                break

    kind = "table"
    if data_start is None:
        # a text-only table (IDs, categories): the header is the first wide row, data follows it
        head = range(min(n, HEAD_SCAN_ROWS))
        widest = max((nonempty[r] for r in head), default=0)
        wide = [r for r in head if nonempty[r] >= max(2, (widest + 1) // 2)]
        if len(wide) >= 2:
            data_start = next(r for r in range(wide[0] + 1, n) if nonempty[r])
            kind = "text_table"

    if data_start is None:  # an all-text sheet (e.g. a README tab): first non-blank row is the header
        first = next((r for r in range(n) if nonempty[r]), None)
        if first is None:
            return {"kind": "empty", "title_rows": [], "header_row": None, "group_header_rows": [],
                    "data_start_row": None, "data_end_row": None, "footnote_rows": []}
        last = next(r for r in range(n - 1, -1, -1) if nonempty[r])
        return {"kind": "text_table", "title_rows": [], "header_row": first + 1, "group_header_rows": [],
                "data_start_row": first + 2 if last > first else None, "data_end_row": last + 1, "footnote_rows": []}

    header = next((r for r in range(data_start - 1, -1, -1) if nonempty[r]), None)
    groups: list[int] = []
    titles: list[int] = []
    if header is not None:
        r = header - 1
        while r >= 0 and nonempty[r]:
            if nonempty[r] < nonempty[header] and nonempty[r] > 1:
                groups.insert(0, r + 1)
            elif nonempty[r] == 1 and _first_nonblank_col(grid[r]) == 0:
                titles.insert(0, r + 1)  # a lone cell in column A is a title; elsewhere it labels a column group
            else:
                groups.insert(0, r + 1)
            r -= 1
        while r >= 0:  # title block above a blank gap
            if nonempty[r]:
                titles.insert(0, r + 1)
            r -= 1

    # trailing footnotes: single-cell text rows at the bottom (blank rows may separate them)
    footnotes: list[int] = []
    end = n - 1
    while end > data_start:
        if not nonempty[end]:
            end -= 1
            continue
        row = grid[end]
        cells = [v for v in row if not _blank(v)]
        if len(cells) == 1 and isinstance(cells[0], str) and not _data_like(cells[0]):
            footnotes.insert(0, end + 1)
            end -= 1
            continue
        break
    return {
        "kind": kind,
        "title_rows": titles,
        "header_row": header + 1 if header is not None else None,
        "group_header_rows": groups,
        "data_start_row": data_start + 1,
        "data_end_row": end + 1,
        "footnote_rows": footnotes,
    }


def profile_grid(grid: list[list[Any]], label: str, layout: dict[str, Any] | None = None) -> dict[str, Any]:
    """Profile one sheet (or CSV). `label` is the sheet name used in cell references; `layout` overrides detection."""
    n_rows = len(grid)
    n_cols = max((len(r) for r in grid), default=0)
    layout = layout or detect_layout(grid)

    def at(r: int, c: int) -> Any:
        row = grid[r]
        return row[c] if c < len(row) else None

    # legend from title + footnote rows
    legend: dict[str, str] = {}
    legend_cells: list[dict[str, Any]] = []
    for r1 in layout["title_rows"] + layout["footnote_rows"]:
        for c in range(n_cols):
            v = at(r1 - 1, c)
            if isinstance(v, str):
                significance = parse_significance_legend(v)  # '* p<0.10, ** p<0.05, *** p<0.01'
                if significance:
                    for sym in significance:
                        legend[sym] = SIGNIFICANCE
                        legend_cells.append({"symbol": sym, "qualifier": SIGNIFICANCE, "cell": f"{label}!{cell_ref(r1 - 1, c)}", "text": _short(v, 140)})
                    continue
                parsed = parse_legend_line(v)
                if parsed:
                    legend[parsed[0]] = parsed[1]
                    legend_cells.append({"symbol": parsed[0], "qualifier": parsed[1], "cell": f"{label}!{cell_ref(r1 - 1, c)}", "text": _short(v, 140)})

    legend_by_len = sorted(legend_cells, key=lambda lc: -len(lc["symbol"]))
    header_r = (layout["header_row"] or 0) - 1
    columns: list[dict[str, Any]] = []
    qual_counts: dict[str, int] = {}
    qual_examples: list[dict[str, Any]] = []
    per_symbol_seen: dict[str, int] = {}
    ann_counts: dict[str, int] = {}
    ann_examples: list[dict[str, Any]] = []
    ds, de = layout["data_start_row"], layout["data_end_row"]
    group_rows = [g - 1 for g in layout["group_header_rows"]]
    current_group: dict[int, Any] = {}

    # one row-major pass over the data region; plain numbers take a fast path (no regex)
    stats = [[0, 0, 0, []] for _ in range(n_cols)]  # n_values, n_numeric, n_text, sample
    if ds and de:
        for r in range(ds - 1, de):
            for c, v in enumerate(grid[r]):
                if v is None or v == "":
                    continue
                tv = type(v)
                st = stats[c]
                if tv is float or tv is int:
                    st[0] += 1
                    st[1] += 1
                    if st[0] <= 3:
                        st[3].append(_short(v))
                    continue
                if tv is str and not v.strip():
                    continue
                st[0] += 1
                if st[0] <= 3:
                    st[3].append(_short(v))
                num, q, ann = parse_cell(v, legend)
                if q is None:
                    st[2] += 1
                    continue
                st[1] += 1
                if ann:
                    for kind in _annotation_kinds(ann):
                        ann_counts[kind] = ann_counts.get(kind, 0) + 1
                        if ann_counts[kind] <= EXAMPLES_PER_QUALIFIER:
                            ann_examples.append({"source_cell": f"{label}!{cell_ref(r, c)}", "original_value": str(v),
                                                 "numeric_value": num, "qualifier": q, "annotation": ann})
                if q != "exact":
                    qual_counts[q] = qual_counts.get(q, 0) + 1
                    if per_symbol_seen.get(q, 0) < EXAMPLES_PER_QUALIFIER:
                        per_symbol_seen[q] = per_symbol_seen.get(q, 0) + 1
                        qual_examples.append({
                            "source_cell": f"{label}!{cell_ref(r, c)}", "original_value": str(v),
                            "numeric_value": num, "qualifier": q,
                            "qualifier_source": next((lc["cell"] for lc in legend_by_len if str(v).strip().startswith(lc["symbol"])), None),
                        })

    for c in range(n_cols):
        header = at(header_r, c) if header_r >= 0 else None
        group = None
        for g in group_rows:
            v = at(g, c)
            if not _blank(v):
                current_group[g] = v
            group = current_group.get(g, group)
        n_values, n_numeric, n_text, sample = stats[c]
        if header is None and n_values == 0:
            continue
        columns.append({
            "col": column_letter(c), "index": c, "header": _short(header, 80),
            "group": _short(group, 80), "n_values": n_values, "n_numeric": n_numeric, "n_text": n_text, "sample": sample,
        })

    preview_rows = []
    last_preview = min(n_rows, (ds or 1) + 2)
    for r in range(0, last_preview):
        preview_rows.append({"row": r + 1, "cells": [_short(v, 40) for v in grid[r][:20]]})
    for r1 in layout["footnote_rows"]:
        preview_rows.append({"row": r1, "cells": [_short(v, 140) for v in grid[r1 - 1][:3]]})

    profile = {
        "sheet": label, "n_rows": n_rows, "n_cols": n_cols, **layout,
        "columns": columns, "qualifier_legend": legend_cells, "qualifier_counts": qual_counts,
        "qualifier_examples": qual_examples, "preview": preview_rows,
    }
    if ann_counts:  # regression-table decorations kept next to the numbers they decorate
        profile["annotation_counts"] = ann_counts
        profile["annotation_examples"] = ann_examples
    if n_rows <= MAX_PROFILE_ROWS_INLINE:
        profile["rows"] = [[_jsonable(v) for v in row] for row in grid]
    return profile


def _annotation_kinds(annotation: str) -> list[str]:
    kinds = []
    if "*" in annotation:
        kinds.append("stars")
    if "()" in annotation:
        kinds.append("parentheses")
    if "[]" in annotation:
        kinds.append("square_brackets")
    return kinds


# ---------------------------------------------------------------- workbooks

def _read_workbook(path: Path) -> tuple[dict[str, list[list[Any]]], dict[str, tuple[int, int]], str]:
    try:
        from python_calamine import CalamineWorkbook

        wb = CalamineWorkbook.from_path(str(path))
        grids, origins = {}, {}
        for name in wb.sheet_names:
            sheet = wb.get_sheet_by_name(name)
            grids[name] = sheet.to_python(skip_empty_area=False)
            origins[name] = tuple(getattr(sheet, "start", None) or (0, 0))
        return grids, origins, "calamine"
    except Exception:
        if path.suffix.lower() != ".xls":
            raise
    import xlrd  # legacy .xls fallback

    book = xlrd.open_workbook(str(path))
    grids = {s.name: [s.row_values(r) for r in range(s.nrows)] for s in book.sheets()}
    return grids, {k: (0, 0) for k in grids}, "xlrd"


def _merged_ranges(path: Path) -> dict[str, list[str]]:
    if path.suffix.lower() not in (".xlsx", ".xlsm") or path.stat().st_size > MERGED_CELL_MAX_BYTES:
        return {}
    try:
        import openpyxl

        wb = openpyxl.load_workbook(path, data_only=True)
        return {ws.title: [str(r) for r in list(ws.merged_cells.ranges)[:50]] for ws in wb.worksheets}
    except Exception:
        return {}


def profile_workbook_job(abs_path: str, source_path: str, sha256: str, cache_dir: str) -> dict[str, Any]:
    """Worker-process entry point. Parses once, caches the grids, returns a JSON-safe profile."""
    from reviewer.ingestion.cache import RunCache

    start = time.perf_counter()
    path = Path(abs_path)
    try:
        grids, origins, engine = _read_workbook(path)
    except Exception as exc:
        return {"source_path": source_path, "error": f"{type(exc).__name__}: {exc}", "seconds": time.perf_counter() - start}
    parse_s = time.perf_counter() - start
    RunCache(cache_dir).save("grid", sha256, grids)
    merged = _merged_ranges(path)
    sheets = []
    for name, grid in grids.items():
        prof = profile_grid(grid, name)
        prof["data_origin"] = list(origins.get(name, (0, 0)))
        prof["merged_ranges"] = merged.get(name, [])
        sheets.append(prof)
    return {
        "source_path": source_path, "engine": engine, "sheets": sheets,
        "parse_seconds": round(parse_s, 2), "seconds": round(time.perf_counter() - start, 2), "error": None,
    }


# ---------------------------------------------------------------- CSV

def read_csv_rows(path: Path) -> tuple[list[tuple[int, list[Any]]], str]:
    """Rows with the 1-based file line on which each record starts.

    .tsv is always tab-separated. Text tables in .txt/.dat and JSON record tables (see `formats`) have
    their own row readers with the same (line, cells) shape; the delimiter returned is then one of
    '\\t', ',', ';', 'whitespace', 'json' or 'jsonl'.
    """
    from reviewer.ingestion.formats import decode, table_rows

    text = decode(path.read_bytes())
    text = text.replace("\r\n", "\n").replace("\r", "\n")  # one newline convention for cells and line numbers
    special = table_rows(path, text)
    if special is not None:
        return special
    if path.suffix.lower() == ".tsv":
        delimiter = "\t"
    else:
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows: list[tuple[int, list[str]]] = []
    start_line = 1
    for record in reader:
        rows.append((start_line, record))
        start_line = reader.line_num + 1
    return rows, delimiter


def _count_lines(path: Path) -> int:
    from reviewer.ingestion.text_loader import read_text_lines

    return len(read_text_lines(path))


def profile_csv(path: Path, source_path: str) -> dict[str, Any]:
    start = time.perf_counter()
    rows, delimiter = read_csv_rows(path)
    grid = [r for _, r in rows]
    starts = [ln for ln, _ in rows]
    layout = detect_layout(grid)
    if delimiter in ("json", "jsonl") and len(grid) > 1 and layout["header_row"] != 1:
        # JSON keys are the header by construction, even when they look like numbers ('2019', '2020')
        layout = {"kind": "table", "title_rows": [], "header_row": 1, "group_header_rows": [], "data_start_row": 2,
                  "data_end_row": len(grid), "footnote_rows": []}
    prof = profile_grid(grid, source_path.rsplit("/", 1)[-1], layout)
    prof.update({
        "source_path": source_path, "delimiter": delimiter, "n_records": len(rows),
        "record_lines": [ln for ln, _ in rows][:MAX_PROFILE_ROWS_INLINE],
        # a record ends where the next begins (JSON records may share a line: never end before the start)
        "record_end_lines": [max(ln, nxt - 1) for ln, nxt in zip(starts, starts[1:MAX_PROFILE_ROWS_INLINE + 1])]
                            + ([] if len(rows) > MAX_PROFILE_ROWS_INLINE else [max(starts[-1] if starts else 1, _count_lines(path))]),
        "seconds": round(time.perf_counter() - start, 3),
    })
    return prof
