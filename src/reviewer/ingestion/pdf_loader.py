"""PDF text extraction and per-page health gate (pypdfium2 only; pdfplumber only on request).

Page classes:
  text        normal digital text layer
  ocr_layer   a full-page scan image with an OCR text layer (text usable, may contain OCR noise,
              so quotes from it need fuzzy matching)
  garbled     a text layer whose tokens mostly fail a plausibility check
  raster_only a full-page image and (almost) no text: needs vision to read
  low_text    little text and no full-page image (figure pages, blank pages)
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

PageClass = Literal["text", "ocr_layer", "garbled", "raster_only", "low_text"]

MIN_TEXT_CHARS = 30
FULL_PAGE_IMAGE = 0.9   # fraction of page area covered by one image
RASTER_IMAGE = 0.5
MIN_QUALITY = 0.6

_CLEAN_TOKEN = re.compile(
    r"^[\(\[\"'“‘]?([A-Za-z]+([-'’][A-Za-z]+)*|[-+−]?\d[\d.,]*%?)[\)\]\"'”’,.;:%]*$"
)
_LABEL = re.compile(
    r"\b(?P<kind>Table|TABLE|Fig\.?|FIG\.?|Figure|FIGURE|Extended Data Fig\.?|Supplementary Table)\s*(?P<num>S?\d+[A-Za-z]?)"
)


@dataclass
class PageRecord:
    page: int  # 1-based
    text: str
    chars: int
    images: int
    max_image_fraction: float
    quality: float
    page_class: PageClass
    needs_vision: bool
    labels: list[str] = field(default_factory=list)    # e.g. ["Table 1", "Fig. 2"] mentioned on the page
    captions: list[str] = field(default_factory=list)  # lines that start with a label (likely captions)

    def location(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


@dataclass
class PdfRecord:
    source_path: str
    pages: list[PageRecord]
    seconds: float
    error: str | None = None


def token_quality(text: str) -> float:
    tokens = text.split()
    if not tokens:
        return 0.0
    return sum(1 for t in tokens if _CLEAN_TOKEN.match(t)) / len(tokens)


def _normalise_label(kind: str, num: str) -> str:
    kind = kind.rstrip(".").lower()
    if kind in ("fig", "figure"):
        return f"Fig. {num}"
    if kind == "extended data fig":
        return f"Extended Data Fig. {num}"
    if kind == "supplementary table":
        return f"Supplementary Table {num}"
    return f"Table {num}"


def find_labels(text: str) -> tuple[list[str], list[str]]:
    labels: list[str] = []
    captions: list[str] = []
    for m in _LABEL.finditer(text):
        label = _normalise_label(m.group("kind"), m.group("num"))
        if label not in labels:
            labels.append(label)
    for line in text.splitlines():
        stripped = line.strip()
        m = _LABEL.match(stripped)
        if m and len(stripped) > len(m.group(0)) + 3:
            captions.append(stripped[:160])
    return labels, captions


def classify_page(chars: int, max_image_fraction: float, quality: float, images: int) -> tuple[PageClass, bool]:
    """Pure decision rule, unit-tested on synthetic numbers. Returns (class, needs_vision)."""
    if chars < MIN_TEXT_CHARS:
        if max_image_fraction >= RASTER_IMAGE:
            return "raster_only", True
        return "low_text", images > 0
    if max_image_fraction >= FULL_PAGE_IMAGE:
        return "ocr_layer", quality < MIN_QUALITY
    if quality < MIN_QUALITY:
        return "garbled", True
    return "text", False


def extract_pdf(path: Path, source_path: str) -> PdfRecord:
    start = time.perf_counter()
    pages: list[PageRecord] = []
    try:
        doc = pdfium.PdfDocument(str(path))
    except Exception as exc:  # corrupt / encrypted / not a PDF
        return PdfRecord(source_path, [], time.perf_counter() - start, f"{type(exc).__name__}: {exc}")
    try:
        for i in range(len(doc)):
            page = doc[i]
            try:
                width, height = page.get_size()
                textpage = page.get_textpage()
                text = textpage.get_text_range().replace("\r\n", "\n").replace("\r", "\n")
                textpage.close()
                images = list(page.get_objects(filter=(pdfium_raw.FPDF_PAGEOBJ_IMAGE,), max_depth=3))
                area = max(width * height, 1.0)
                max_frac = 0.0
                for img in images:
                    left, bottom, right, top = img.get_bounds()
                    max_frac = max(max_frac, max(0.0, right - left) * max(0.0, top - bottom) / area)
                max_frac = min(max_frac, 1.0)
                quality = token_quality(text)
                chars = len(text.strip())
                page_class, needs_vision = classify_page(chars, max_frac, quality, len(images))
                labels, captions = find_labels(text)
                pages.append(PageRecord(i + 1, text, chars, len(images), round(max_frac, 3), round(quality, 3),
                                        page_class, needs_vision, labels, captions))
            finally:
                page.close()
    finally:
        doc.close()
    return PdfRecord(source_path, pages, time.perf_counter() - start)


def extract_tables_on_page(path: Path, page_number: int) -> list[list[list[str | None]]]:
    """Targeted pdfplumber fallback for ONE flagged table page. Never call it on a whole document."""
    import pdfplumber

    with pdfplumber.open(path, pages=[page_number]) as pdf:
        return [table for page in pdf.pages for table in page.extract_tables()]
