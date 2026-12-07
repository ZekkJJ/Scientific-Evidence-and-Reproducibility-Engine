"""Data formats beyond CSV/Excel/R: text tables in .txt/.dat, JSON records, binary data frames, and the
formats we recognise as data but cannot read here.

- A .txt/.dat file is a table only when it clearly is one: the first lines split into the same number of
  columns (tab, comma, semicolon or runs of whitespace), the first row (or a commented line just above the
  data) reads like a header, and the data rows are numeric. Anything else (a README.txt) stays a document.
- A .json file is a table when it holds a list of flat records, a `{"data": [...]}`-style wrapper around
  one, or pandas' split layout (`{"columns": [...], "data": [[...]]}`); .jsonl/.ndjson when every line is a
  flat record. Anything else stays a document.
- Stata .dta is read with pandas' own reader. SPSS (.sav/.zsav/.por) needs pyreadstat and Parquet/Feather
  need pyarrow; when the package is not installed the file is reported as "cannot read: ... not installed"
  instead of being dropped. Pickles are never loaded (unpickling can execute code).

All of these tables go through the existing paths: text and JSON tables are 'csv' files (rows keep their
source line, so citations stay `{paper}:{file}:L{n}`), binary data frames are 'rdata' files (profiled in
the worker pool, cached as frames, cited as `{paper}:{file}:{object}`). Nothing here executes content.
"""

from __future__ import annotations

import csv
import functools
import importlib.util
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TEXT_TABLE_SUFFIXES = (".txt", ".dat")
JSON_SUFFIXES = (".json",)
JSON_LINES_SUFFIXES = (".jsonl", ".ndjson")
R_SUFFIXES = (".rda", ".rdata", ".rds")

SNIFF_BYTES = 65_536
SNIFF_LINES = 40
MIN_TABLE_LINES = 3            # a header and at least two data rows
MIN_NUMERIC_SHARE = 0.5        # whitespace tables: share of numeric data cells
NUMERIC_COLUMN_SHARE = 0.8     # a column is numeric when this share of its data cells are numbers
JSON_FULL_SNIFF_BYTES = 25_000_000
COMMENT_PREFIXES = ("#", "%", "//")
DOC_STEMS = ("readme", "license", "licence", "changelog", "changes", "citation", "notes", "news", "authors",
             "install", "requirements", "description", "manifest", "copying", "contributing")
JSON_RECORD_KEYS = ("data", "records", "rows", "results", "items", "observations", "entries", "values", "samples")

_SCALAR = (str, int, float, bool, type(None))
_NUMERIC_TOKEN = re.compile(r"^[-+−]?(?:\d+(?:[.,]\d+)?|\.\d+)(?:[eE][-+]?\d+)?%?$")


# ---------------------------------------------------------------- binary data frames


@dataclass(frozen=True)
class FrameFormat:
    label: str                 # how the format is named in notes, e.g. 'Parquet'
    modules: tuple[str, ...]   # any one of these makes it readable; () = pandas alone is enough
    package: str               # the package to name when none is installed


FRAME_FORMATS: dict[str, FrameFormat] = {
    ".dta": FrameFormat("Stata .dta", (), "pandas"),
    ".sav": FrameFormat("SPSS .sav", ("pyreadstat",), "pyreadstat"),
    ".zsav": FrameFormat("SPSS .zsav", ("pyreadstat",), "pyreadstat"),
    ".por": FrameFormat("SPSS .por", ("pyreadstat",), "pyreadstat"),
    ".parquet": FrameFormat("Parquet", ("pyarrow", "fastparquet"), "pyarrow"),
    ".pq": FrameFormat("Parquet", ("pyarrow", "fastparquet"), "pyarrow"),
    ".feather": FrameFormat("Feather", ("pyarrow",), "pyarrow"),
}

# Recognised as data files, never read by this version (kind 'other', reported as unreadable).
UNSUPPORTED_DATA: dict[str, str] = {
    ".pkl": "cannot read: Python pickle files are never loaded, because unpickling can execute code",
    ".pickle": "cannot read: Python pickle files are never loaded, because unpickling can execute code",
    ".joblib": "cannot read: joblib files are pickles and are never loaded, because unpickling can execute code",
    ".h5": "cannot read: HDF5 files are not supported by this version",
    ".hdf5": "cannot read: HDF5 files are not supported by this version",
    ".hdf": "cannot read: HDF files are not supported by this version",
    ".nc": "cannot read: netCDF files are not supported by this version",
    ".mat": "cannot read: MATLAB .mat files are not supported by this version",
    ".npy": "cannot read: NumPy .npy files are not supported by this version",
    ".npz": "cannot read: NumPy .npz files are not supported by this version",
    ".sqlite": "cannot read: SQLite databases are not supported by this version",
    ".db": "cannot read: database files are not supported by this version",
    ".sas7bdat": "cannot read: SAS .sas7bdat files are not supported by this version",
    ".xpt": "cannot read: SAS transport .xpt files are not supported by this version",
}


def suffix_of(path: str | Path) -> str:
    name = str(path).replace("\\", "/").rsplit("/", 1)[-1]
    return ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""


@functools.lru_cache(maxsize=None)
def module_available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def frame_format(path: str | Path) -> FrameFormat | None:
    return FRAME_FORMATS.get(suffix_of(path))


def unreadable_reason(path: str | Path) -> str | None:
    """Why a recognised data file cannot be read here, or None when it can (or is not a data file we know)."""
    suffix = suffix_of(path)
    if suffix in UNSUPPORTED_DATA:
        return UNSUPPORTED_DATA[suffix]
    fmt = FRAME_FORMATS.get(suffix)
    if fmt is not None and fmt.modules and not any(module_available(m) for m in fmt.modules):
        return f"cannot read: {fmt.label} needs {fmt.package}, not installed"
    return None


def read_frame_file(path: Path) -> dict[str, Any]:
    """{object name: DataFrame} for a binary data-frame file. Runs in the worker pool (see rdata_loader)."""
    import pandas as pd

    reason = unreadable_reason(path)
    if reason:
        raise ImportError(reason)
    suffix = suffix_of(path)
    if suffix == ".dta":
        try:
            df = pd.read_stata(path)
        except ValueError:  # e.g. value labels that are not unique: keep the codes
            df = pd.read_stata(path, convert_categoricals=False)
    elif suffix in (".sav", ".zsav", ".por"):
        df = pd.read_spss(path)
    elif suffix in (".parquet", ".pq"):
        df = pd.read_parquet(path)
    elif suffix == ".feather":
        df = pd.read_feather(path)
    else:
        raise ValueError(f"not a data-frame format: {suffix or path.name}")
    return {path.stem: df}


# ---------------------------------------------------------------- shared text helpers


def decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


def _head_text(path: Path, n: int = SNIFF_BYTES) -> tuple[str, bool]:
    with path.open("rb") as fh:
        raw = fh.read(n + 1)
    truncated = len(raw) > n
    raw = raw[:n]
    if b"\x00" in raw:
        return "", truncated  # binary
    return decode(raw), truncated


def _doc_like_name(path: Path) -> bool:
    stem = path.stem.casefold()
    return any(stem == d or stem.startswith(d + "_") or stem.startswith(d + "-") or stem.startswith(d + ".")
               for d in DOC_STEMS) or stem.startswith("readme")


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith(COMMENT_PREFIXES)


def _strip_comment(line: str) -> str:
    s = line.lstrip()
    for p in COMMENT_PREFIXES:
        if s.startswith(p):
            return s[len(p):].strip()
    return s.strip()


def _numeric(token: str) -> bool:
    t = token.strip().strip('"')
    return bool(t) and bool(_NUMERIC_TOKEN.match(t))


# ---------------------------------------------------------------- text tables (.txt / .dat)


@dataclass(frozen=True)
class TextTableShape:
    delimiter: str            # '\t', ',', ';' or 'whitespace'
    n_cols: int
    header_line: int          # 1-based line of the header row
    comment_header: bool      # the header is a commented line just above the data


def _splitter(delimiter: str):
    if delimiter == "whitespace":
        return lambda line: line.split()
    return lambda line: next(csv.reader([line], delimiter=delimiter), [])


def sniff_text_table(text: str, *, truncated: bool = False) -> TextTableShape | None:
    """The shape of a delimited text table, or None when the text is not clearly one (stay conservative)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if truncated and len(lines) > 1:
        lines = lines[:-1]  # the last line of a partial read may be cut
    content = [(no, ln) for no, ln in enumerate(lines, start=1) if ln.strip() and not _is_comment(ln)][:SNIFF_LINES]
    if len(content) < MIN_TABLE_LINES:
        return None
    for delimiter in ("\t", ",", ";", "whitespace"):
        if delimiter != "whitespace" and not all(delimiter in ln for _, ln in content):
            continue
        shape = _shape(lines, content, delimiter)
        if shape is not None:
            return shape
        if delimiter != "whitespace":
            return None  # every line has this delimiter but the rows do not form a table
    return None


def _shape(lines: list[str], content: list[tuple[int, str]], delimiter: str) -> TextTableShape | None:
    split = _splitter(delimiter)
    rows = [[c.strip() for c in split(ln)] for _, ln in content]
    n = len(rows[1])
    if n < 2 or any(len(r) != n for r in rows[1:]):
        return None

    def header_like(cells: list[str]) -> bool:
        return len(cells) == n and all(c and not _numeric(c) for c in cells) and any(ch.isalpha() for c in cells for ch in c)

    if header_like(rows[0]):
        header_line, comment_header, data = content[0][0], False, rows[1:]
    else:
        # a commented header right above the first data row, e.g. '# time_s  voltage_V'
        first = content[0][0]
        prev = next((i for i in range(first - 2, -1, -1) if lines[i].strip()), None)
        if prev is None or not _is_comment(lines[prev]) or not header_like([c.strip() for c in split(_strip_comment(lines[prev]))]):
            return None
        header_line, comment_header, data = prev + 1, True, rows
        if len(rows[0]) != n:
            return None
    if len(data) < MIN_TABLE_LINES - 1:
        return None
    numeric_cols = sum(1 for c in range(n) if sum(_numeric(r[c]) for r in data) >= NUMERIC_COLUMN_SHARE * len(data))
    if numeric_cols == 0:
        return None
    if delimiter == "whitespace":  # the weakest delimiter: demand mostly numbers
        share = sum(_numeric(v) for r in data for v in r) / (len(data) * n)
        if share < MIN_NUMERIC_SHARE:
            return None
    return TextTableShape(delimiter, n, header_line, comment_header)


def looks_like_text_table(path: Path) -> bool:
    if _doc_like_name(path):
        return False
    try:
        text, truncated = _head_text(path)
    except OSError:
        return False
    return bool(text) and sniff_text_table(text, truncated=truncated) is not None


def read_text_table_rows(text: str) -> tuple[list[tuple[int, list[str]]], str] | None:
    """Rows of a text table with their 1-based source line, or None if the text is not a table.

    Blank lines become empty rows and comment lines single-cell rows (titles or footnotes), so every
    row keeps the line it came from; a commented header loses its comment marker.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    shape = sniff_text_table(text)
    if shape is None:
        return None
    split = _splitter(shape.delimiter)
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # the empty string after the final newline is not a line
    rows: list[tuple[int, list[str]]] = []
    for no, line in enumerate(lines, start=1):
        if not line.strip():
            rows.append((no, []))
        elif no == shape.header_line and shape.comment_header:
            rows.append((no, [c.strip() for c in split(_strip_comment(line))]))
        elif _is_comment(line):
            rows.append((no, [line.strip()]))
        else:
            rows.append((no, [c.strip() for c in split(line)]))
    return rows, shape.delimiter


# ---------------------------------------------------------------- JSON records


def _flat(rec: Any) -> bool:
    return isinstance(rec, dict) and bool(rec) and all(isinstance(v, _SCALAR) for v in rec.values())


def _table_from_records(records: list[Any]) -> tuple[list[str], list[list[Any]]] | None:
    if not records or not all(_flat(r) for r in records):
        return None
    header: dict[str, None] = {}
    for r in records:
        for k in r:
            header.setdefault(str(k), None)
    keys = list(header)
    return keys, [[r.get(k) for k in keys] for r in records]


def json_table(obj: Any) -> tuple[list[str], list[list[Any]], str | None] | None:
    """(header, rows, wrapper key) when a parsed JSON value is a table of flat records, else None."""
    if isinstance(obj, list):
        t = _table_from_records(obj)
        return (*t, None) if t else None
    if not isinstance(obj, dict):
        return None
    cols, data = obj.get("columns"), obj.get("data")
    if (isinstance(cols, list) and cols and all(isinstance(c, (str, int, float)) for c in cols) and isinstance(data, list)
            and data and all(isinstance(r, list) and len(r) == len(cols) and all(isinstance(v, _SCALAR) for v in r) for r in data)):
        return [str(c) for c in cols], [list(r) for r in data], "data"
    keys = [k for k in JSON_RECORD_KEYS if isinstance(obj.get(k), list)]
    if not keys:
        lists = [k for k, v in obj.items() if isinstance(v, list)]
        keys = lists if len(lists) == 1 else []
    if len(keys) != 1:
        return None
    t = _table_from_records(obj[keys[0]])
    return (*t, keys[0]) if t else None


def _array_start(text: str, key: str | None) -> int | None:
    """Index of the '[' that opens the records array (top level, or the value of `key`)."""
    if key is None:
        m = re.match(r"\s*\[", text)
        return m.end() - 1 if m else None
    m = re.search(r'"' + re.escape(key) + r'"\s*:\s*\[', text)
    return m.end() - 1 if m else None


def _element_lines(text: str, start: int, count: int) -> list[int] | None:
    """1-based line on which each of the first `count` elements of the array opening at `start` begins."""
    decoder = json.JSONDecoder()
    idx, line, last = start + 1, 1 + text.count("\n", 0, start + 1), start + 1
    out: list[int] = []
    n = len(text)
    while len(out) < count and idx < n:
        while idx < n and text[idx] in " \t\r\n,":
            idx += 1
        if idx >= n or text[idx] == "]":
            break
        line += text.count("\n", last, idx)
        last = idx
        out.append(line)
        try:
            _, idx = decoder.raw_decode(text, idx)
        except ValueError:
            return None
    return out if len(out) == count else None


def read_json_rows(text: str) -> list[tuple[int, list[Any]]] | None:
    """Rows of a JSON table: the keys as a header on line 1, then one row per record on the line it starts."""
    try:
        obj = json.loads(text)
    except ValueError:
        return None
    table = json_table(obj)
    if table is None:
        return None
    header, rows, key = table
    start = _array_start(text, key)
    lines = _element_lines(text, start, len(rows)) if start is not None else None
    lines = lines or [1] * len(rows)
    return [(1, header)] + list(zip(lines, rows))


def read_json_lines_rows(text: str) -> list[tuple[int, list[Any]]] | None:
    """Rows of a JSON-lines table: one flat record per non-blank line (header on line 1)."""
    records: list[tuple[int, dict]] = []
    for no, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            return None
        if not _flat(rec):
            return None
        records.append((no, rec))
    t = _table_from_records([r for _, r in records])
    if t is None:
        return None
    header, rows = t
    return [(1, header)] + [(no, row) for (no, _), row in zip(records, rows)]


def looks_like_json_table(path: Path) -> bool:
    suffix = suffix_of(path)
    try:
        size = path.stat().st_size
        if size == 0:
            return False
        if size > JSON_FULL_SNIFF_BYTES:  # too big to parse at discovery: decide from the opening bytes
            head, _ = _head_text(path, 4096)
            if suffix in JSON_LINES_SUFFIXES:
                return bool(re.match(r"\s*\{", head))
            return bool(re.match(r'\s*\[\s*\{|\s*\{\s*"(?:' + "|".join(JSON_RECORD_KEYS) + r')"\s*:\s*\[\s*\{', head))
        text = decode(path.read_bytes())
    except OSError:
        return False
    if suffix in JSON_LINES_SUFFIXES:
        rows = read_json_lines_rows(text)
        return rows is not None and len(rows) >= 2
    try:
        return json_table(json.loads(text)) is not None
    except ValueError:
        return False


def table_rows(path: Path, text: str) -> tuple[list[tuple[int, list[Any]]], str] | None:
    """Rows (with source lines) for the non-CSV text tables, or None to fall back to the CSV reader."""
    suffix = suffix_of(path)
    if suffix in JSON_SUFFIXES:
        rows = read_json_rows(text)
        if rows is None:
            raise ValueError("JSON file is not a table of flat records")
        return rows, "json"
    if suffix in JSON_LINES_SUFFIXES:
        rows = read_json_lines_rows(text)
        if rows is None:
            raise ValueError("JSON-lines file is not a table of flat records")
        return rows, "jsonl"
    if suffix in TEXT_TABLE_SUFFIXES:
        return read_text_table_rows(text)
    return None


# ---------------------------------------------------------------- classification


def refine_kind(abs_path: Path, kind: str) -> str:
    """Promote a .txt/.dat/.json/.jsonl file to 'csv' when its content is clearly a table."""
    suffix = suffix_of(abs_path)
    try:
        if suffix in TEXT_TABLE_SUFFIXES and looks_like_text_table(abs_path):
            return "csv"
        if suffix in JSON_SUFFIXES + JSON_LINES_SUFFIXES and looks_like_json_table(abs_path):
            return "csv"
    except Exception:  # a file we cannot sniff keeps its extension's kind
        return kind
    return kind
