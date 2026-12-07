"""Static indexing of text documents (README, .Rd, DESCRIPTION) and code files for file:line citations.

Code is never executed here; it is only read so that findings can cite exact lines.

Jupyter notebooks are JSON, so their code cells are read out of it: each code cell becomes an anchor
`{paper}:{file}:cell{n}` (n counts every cell of the notebook from 1, markdown cells included) whose
excerpt is the cell's source, and whose location maps each source line to the line of the .ipynb file
that holds it. "notebook.ipynb cell 3 line 5" is therefore `{paper}:{file}:cell3`, and line 5 of that cell
is the ordinary line anchor `{paper}:{file}:L{line_map[4]}` into the raw file. Notebooks are never run.
"""

from __future__ import annotations

import bisect
import json
from pathlib import Path
from typing import Any

PREVIEW_LINES = 60
MAX_NOTEBOOK_CELL_ANCHORS = 500


def read_text_lines(path: Path) -> list[str]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc).splitlines()
        except UnicodeDecodeError:
            continue
    return []


def profile_text(path: Path, source_path: str) -> dict[str, Any]:
    lines = read_text_lines(path)
    title = next((ln.lstrip("# ").strip() for ln in lines if ln.startswith("#")), None)
    return {
        "source_path": source_path,
        "n_lines": len(lines),
        "title": title,
        "preview": [{"line": i + 1, "text": ln[:200]} for i, ln in enumerate(lines[:PREVIEW_LINES])],
    }


# ---------------------------------------------------------------- Jupyter notebooks


def notebook_cell_anchor_id(paper_id: str, source_path: str, cell: int) -> str:
    if cell < 1:
        raise ValueError("notebook cells are 1-based")
    return f"{paper_id}:{source_path}:cell{cell}"


def _line_index(lines: list[str]) -> dict[str, list[int]]:
    """Raw .ipynb lines keyed by their JSON string literal (indent and trailing comma removed)."""
    index: dict[str, list[int]] = {}
    for i, line in enumerate(lines):
        key = line.strip()
        if key.endswith(","):
            key = key[:-1].rstrip()
        if key.startswith('"'):
            index.setdefault(key, []).append(i)
    return index


def _find_line(index: dict[str, list[int]], part: str, cursor: int) -> int | None:
    best = None
    for enc in dict.fromkeys((json.dumps(part, ensure_ascii=False), json.dumps(part))):
        hits = index.get(enc)
        if hits:
            k = bisect.bisect_left(hits, cursor)
            if k < len(hits) and (best is None or hits[k] < best):
                best = hits[k]
    return best


def notebook_cells(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """(notebook metadata, cells). Each cell: number, type, source, its lines and the 1-based raw-file line of each.

    The file line is found by matching each source string to the JSON line that holds it, in order; it is
    None when the notebook is not laid out one source line per file line (e.g. minified JSON)."""
    lines = read_text_lines(path)
    nb = json.loads("\n".join(lines))
    if not isinstance(nb, dict):
        raise ValueError("not a Jupyter notebook (top level is not an object)")
    raw_cells = nb.get("cells")
    if raw_cells is None and isinstance(nb.get("worksheets"), list):  # nbformat 3
        raw_cells = [c for ws in nb["worksheets"] if isinstance(ws, dict) for c in ws.get("cells", []) or []]
    if not isinstance(raw_cells, list):
        raise ValueError("not a Jupyter notebook (no cells)")
    index = _line_index(lines)
    cursor = 0
    cells: list[dict[str, Any]] = []
    for n, cell in enumerate(raw_cells, start=1):
        if not isinstance(cell, dict):
            continue
        src = cell.get("source", cell.get("input", ""))
        parts = [p if isinstance(p, str) else str(p) for p in (src if isinstance(src, list) else [src])]
        part_lines: list[int | None] = []
        for part in parts:
            hit = _find_line(index, part, cursor) if part else None
            if hit is not None:
                cursor = hit + 1
            part_lines.append(None if hit is None else hit + 1)
        text = "".join(parts)
        code_lines = text.split("\n")
        if code_lines and code_lines[-1] == "":
            code_lines.pop()
        line_map: list[int | None] = [None] * len(code_lines)
        k, at_start = 0, True
        for part, file_line in zip(parts, part_lines):
            for ch in part:
                if at_start and k < len(line_map):
                    line_map[k] = file_line
                at_start = False
                if ch == "\n":
                    k += 1
                    at_start = True
        known = [x for x in line_map if x is not None]
        cells.append({
            "cell": n, "cell_type": str(cell.get("cell_type", "unknown")), "source": text, "lines": code_lines,
            "line_map": line_map, "start_line": min(known) if known else None, "end_line": max(known) if known else None,
            "execution_count": cell.get("execution_count", cell.get("prompt_number")),
        })
    meta = nb.get("metadata") if isinstance(nb.get("metadata"), dict) else {}
    kernel = meta.get("kernelspec") if isinstance(meta.get("kernelspec"), dict) else {}
    info = meta.get("language_info") if isinstance(meta.get("language_info"), dict) else {}
    language = kernel.get("language") or info.get("name")
    return {"n_lines": len(lines), "language": language, "nbformat": nb.get("nbformat")}, cells


def profile_notebook(path: Path, source_path: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """(file profile, code cells). The profile's preview lists code lines as 'cell N line K' with their file line."""
    meta, cells = notebook_cells(path)
    code = [c for c in cells if c["cell_type"] == "code" and c["source"].strip()]
    title = next((ln.lstrip("# ").strip() for c in cells if c["cell_type"] == "markdown"
                  for ln in c["lines"] if ln.startswith("#")), None)
    preview: list[dict[str, Any]] = []
    for c in code:
        for k, (text, file_line) in enumerate(zip(c["lines"], c["line_map"]), start=1):
            if len(preview) >= PREVIEW_LINES:
                break
            preview.append({"line": file_line, "cell": c["cell"], "cell_line": k, "text": text[:200]})
    profile = {
        "source_path": source_path, "format": "jupyter_notebook", "n_lines": meta["n_lines"], "title": title,
        "language": meta["language"], "nbformat": meta["nbformat"], "n_cells": len(cells), "n_code_cells": len(code),
        "code_cells": [{"cell": c["cell"], "start_line": c["start_line"], "end_line": c["end_line"], "n_lines": len(c["lines"])}
                       for c in code[:MAX_NOTEBOOK_CELL_ANCHORS]],
        "preview": preview,
    }
    return profile, code
