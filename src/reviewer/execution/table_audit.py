"""Printed tables checked against themselves: a count printed with its percentage, '17 (80.0)', implies a denominator
(17 / 80.0% = 21). In a table column whose other rows all imply about the same denominator, a cell implying a very
different one is misprinted: its count or its percentage. This is deterministic and reads only the page text. It
involves no claim, no reported value and no verdict: the adjudicator lists each finding as a documented problem,
citing the receipt and the page.

Conservative by construction: a column must have at least MIN_ROWS rows, MIN_AGREEMENT of them on one denominator,
and the suspect cell must be off by a factor of OUTLIER. The other cells of its row must fit their own columns, so a
row with its own denominator (a subgroup, a mean with its SD) is never flagged.
"""

from __future__ import annotations

import hashlib
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

import re

from reviewer.evidence.store import EvidenceStore
from reviewer.execution.receipts import ExecutionReceipt

# '17 (80.0)', '1,716 (80.9%)': a whole count, then a percentage in brackets. A count that is the tail of a decimal
# ('1.30 (0.93-1.83)') or of a word is not a count.
PAIR = re.compile(r"(?<![\d.,\w])(\d{1,3}(?:,\d{3})+|\d+)\s?\(\s?(\d{1,3}(?:\.\d+)?)\s?%?\s?\)")
PAGE_TYPES = ("pdf_text", "supplement_pdf")
MIN_ROWS = 5          # a column needs this many rows to define its denominator
AGREE = 0.15          # a row within 15% of the column's median denominator agrees with it
MIN_AGREEMENT = 0.8   # share of a column's rows that must agree before any of its cells is judged
OUTLIER = 2.0         # a misprint implies a denominator at least twice as far from the column's
GAP = 3               # the rows of one table are at most this many lines apart
MAX_FINDINGS = 3
CODE_HASH = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


@dataclass(frozen=True)
class Cell:
    text: str
    count: int
    percent: float
    low: float   # the denominators the printed (rounded) percentage allows
    high: float

    @property
    def implied(self) -> float:
        return self.count * 100 / self.percent


def _cell(m: re.Match) -> Cell | None:
    count, printed = int(m.group(1).replace(",", "")), m.group(2)
    percent = float(printed)
    if count <= 0 or not 0 < percent <= 100:
        return None
    half = 0.5 * 10 ** -(len(printed.split(".")[1]) if "." in printed else 0)
    low_p = percent - half
    return Cell(m.group(0), count, percent, count * 100 / (percent + half),
                count * 100 / low_p if low_p > 0 else float("inf"))


def _rows(text: str) -> list[tuple[int, str, list[Cell | None]]]:
    rows = []
    for n, line in enumerate(text.splitlines()):
        matches = list(PAIR.finditer(line))
        if len(matches) >= 2:
            rows.append((n, line.strip(), [_cell(m) for m in matches]))
    return rows


def _blocks(rows):
    """Runs of rows with the same number of cells, at most GAP lines apart: one table each."""
    block = []
    for row in rows:
        if block and (row[0] - block[-1][0] > GAP or len(row[2]) != len(block[-1][2])):
            yield block
            block = []
        block.append(row)
    if block:
        yield block


def _fits(c: Cell, denominator: float) -> bool:
    return c.high >= denominator / (1 + AGREE) and c.low <= denominator * (1 + AGREE)


def _far(c: Cell, denominator: float) -> bool:
    return c.high < denominator / OUTLIER or c.low > denominator * OUTLIER


def _column_denominators(block) -> dict[int, tuple[float, int]]:
    """{column: (median denominator, rows)} for each column that agrees on one denominator."""
    out = {}
    for j in range(len(block[0][2])):
        cells = [row[2][j] for row in block]
        if any(c is None for c in cells) or len(cells) < MIN_ROWS:
            continue  # a zero, or a value over 100, means the column is not a count with its percentage
        median = statistics.median(c.implied for c in cells if c.high != float("inf"))
        if sum(_fits(c, median) for c in cells) >= MIN_AGREEMENT * len(cells):
            out[j] = (median, len(cells))
    return out


def audit_page(text: str) -> list[dict]:
    findings = []
    for block in _blocks(_rows(text)):
        columns = _column_denominators(block)
        for _, line, cells in block:
            for j, (denominator, n_rows) in columns.items():
                c = cells[j]
                if not _far(c, denominator):
                    continue
                others = [cells[k] for k in columns if k != j]
                if not others or sum(_fits(cells[k], columns[k][0]) for k in columns if k != j) * 2 <= len(others):
                    continue  # the row has its own denominator, or nothing to compare with
                examples = [row[2][j].text for row in block if row[2][j] is not c and _fits(row[2][j], denominator)][:2]
                findings.append({"printed": c.text, "count": c.count, "percent": c.percent,
                                 "implied_denominator": round(c.implied), "column_denominator": round(denominator),
                                 "other_rows": n_rows - 1, "column": j + 1,
                                 "percent_of_column_denominator": round(c.count * 100 / denominator, 1),
                                 "row": line, "examples": examples})
    return findings


def audit_printed_tables(store: EvidenceStore, paper_id: str) -> list[ExecutionReceipt]:
    """One 'ok' receipt per misprinted count or percentage found on the paper's pages."""
    index = store.indexes.get(paper_id)
    if index is None:
        return []
    out: list[ExecutionReceipt] = []
    for a in index.anchors:
        if a.source_type not in PAGE_TYPES or "page" not in a.location:
            continue
        started = time.perf_counter()
        for f in audit_page(a.content_excerpt):
            if len(out) >= MAX_FINDINGS:
                return out
            n = len(out) + 1
            digest = hashlib.sha256(f"{a.anchor_id}|{f['row']}|{f['column']}".encode()).hexdigest()[:10]
            value = {k: f[k] for k in ("printed", "count", "percent", "implied_denominator", "column_denominator",
                                       "other_rows", "column", "percent_of_column_denominator")}
            out.append(ExecutionReceipt(
                run_id=f"R-{paper_id}-AUDIT{n}-{digest}", test_id=f"AUDIT{n}", claim_id=None, lane="builtin_operator",
                input_anchors=[a.anchor_id], code_hash=CODE_HASH, status="ok", computed_value=value,
                computed_metadata={"operation": "count_percent_column_audit", "page": a.location["page"],
                                   "source": a.source_path, "row": f["row"], "examples": f["examples"]},
                duration_ms=int((time.perf_counter() - started) * 1000)))
    return out
