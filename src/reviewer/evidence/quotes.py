"""Quote matching shared by the compiler (claim, erratum and concern quotes) and the citation linker.

Matching is strict on clean digital text, spreadsheet cells, CSV/code/doc lines, and fuzzy only on
pages the health gate flagged as scanned (OCR text layer) or that were transcribed by a vision
model, where spacing and character noise are expected.
"""

from __future__ import annotations

import re

from reviewer.evidence.models import EvidenceAnchor
from reviewer.evidence.store import EvidenceStore
from reviewer.textnorm import compact, contains, fuzzy_ratio, normalize

PAGE_TYPES = ("pdf_text", "supplement_pdf", "pdf_vision")
LINE_KINDS = ("doc", "code", "csv")
MAX_LINE_SPAN = 40


def is_fuzzy(anchor: EvidenceAnchor) -> bool:
    return anchor.source_type == "pdf_vision" or anchor.location.get("page_class") == "ocr_layer"


def quote_in(anchor: EvidenceAnchor | None, quote: str | None) -> bool:
    if anchor is None or not quote or not quote.strip():
        return False
    return contains(anchor.content_excerpt, quote, fuzzy=is_fuzzy(anchor))


def _line_range(store: EvidenceStore, paper_id: str, source_path: str, quote: str) -> str | None:
    """Find the line span of a doc/code/CSV file that holds `quote` (strict match)."""
    index = store.indexes[paper_id]
    source = next((f for f in index.files if f.source_path == source_path), None)
    if source is None or source.kind not in LINE_KINDS:
        return None
    lines = store._file_lines(index, source)
    head = normalize(quote).casefold()[:20]
    for i, line in enumerate(lines):
        if head not in normalize(line).casefold():
            continue
        for j in range(i, min(len(lines), i + MAX_LINE_SPAN)):
            if contains("\n".join(lines[i:j + 1]), quote):
                return f"{paper_id}:{source_path}:L{i + 1}" + ("" if j == i else f"-L{j + 1}")
    return None


def locate_quote(store: EvidenceStore, paper_id: str, quote: str, hint: str | None = None) -> str | None:
    """Return an anchor of `paper_id` that holds `quote`: the hint first, then every page and text file."""
    if not quote or not quote.strip() or paper_id not in store.indexes:
        return None
    if hint:
        anchor = store.resolve(hint)
        if anchor is not None and anchor.paper_id == paper_id and quote_in(anchor, quote):
            return hint
    index = store.indexes[paper_id]
    pages = [a for a in index.anchors if a.source_type in PAGE_TYPES and "page" in a.location]
    hint_path = store.resolve(hint).source_path if hint and store.resolve(hint) else None
    pages.sort(key=lambda a: (a.source_path != hint_path, a.source_path != index.main_pdf, a.source_path, a.location.get("page", 0)))
    for a in pages:
        if quote_in(a, quote):
            return a.anchor_id
    paths = [f.source_path for f in index.files if f.kind in LINE_KINDS]
    if hint_path in paths:
        paths.remove(hint_path)
        paths.insert(0, hint_path)
    for path in paths:
        found = _line_range(store, paper_id, path, quote)
        if found:
            return found
    return None


def locate_fuzzy(store: EvidenceStore, paper_id: str, quote: str, hint: str | None = None,
                 threshold: float = 0.9, min_chars: int = 25) -> str | None:
    """A page whose text holds `quote` almost verbatim (paraphrase-proof: the ratio is over the whole quote)."""
    if not quote or len(compact(quote)) < min_chars or paper_id not in store.indexes:
        return None
    needle = compact(quote)
    pages = [a for a in store.indexes[paper_id].anchors if a.source_type in PAGE_TYPES and "page" in a.location]
    pages.sort(key=lambda a: a.anchor_id != hint)
    best, best_id = 0.0, None
    for a in pages:
        r = fuzzy_ratio(compact(a.content_excerpt), needle)
        if r > best:
            best, best_id = r, a.anchor_id
        if best >= 0.99:
            break
    return best_id if best >= threshold else None


_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE.split(normalize(text)) if s.strip()]
