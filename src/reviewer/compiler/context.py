"""Build the compiler's view of one paper: page texts (with health flags) and a compact data manifest.

The model only ever sees anchors that exist, so every anchor it cites can be resolved. Pages the
health gate flagged are labelled: OCR pages (quotes are matched fuzzily later), image-only pages
(shown as their vision transcription when one exists, otherwise marked as not readable), and
pages whose text duplicates another file are folded into one reference.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from reviewer.evidence.store import EvidenceStore
from reviewer.ingestion.text_loader import read_text_lines
from reviewer.textnorm import normalize

MAX_PAGE_CHARS = 16000
MAX_TEXT_CHARS = 160_000
MAX_DOC_CHARS = 6000
MAX_DOCS_CHARS = 36_000  # all documents together (README, notes, text files unpacked from supplied archives)
MAX_DOC_LINE_CHARS = 2000  # one-line JSON or XML would otherwise fill the prompt
MAX_MANIFEST_CHARS = 50_000
MAX_CODE_CHARS = 24_000  # the authors' analysis code, shown as text (never run)
MAX_CODE_LINE_CHARS = 300
PAGE_TYPES = ("pdf_text", "supplement_pdf")


@dataclass
class PaperContext:
    paper_id: str
    text_block: str
    manifest_block: str
    code_block: str = ""
    ocr_pages: set[str] = field(default_factory=set)
    unread_pages: list[str] = field(default_factory=list)  # image-only pages without a transcription
    duplicate_pages: dict[str, str] = field(default_factory=dict)
    truncated: list[str] = field(default_factory=list)


def _page_anchors(store: EvidenceStore, paper_id: str):
    index = store.indexes[paper_id]
    main = index.main_pdf
    pages = [a for a in index.anchors if a.source_type in PAGE_TYPES and "page" in a.location]
    pages.sort(key=lambda a: (a.source_path != main, a.source_path, a.location["page"]))
    vision = {a.anchor_id.rsplit(":vision", 1)[0]: a for a in index.anchors if a.source_type == "pdf_vision"}
    return pages, vision


def build_text_block(store: EvidenceStore, paper_id: str, ctx: PaperContext) -> str:
    pages, vision = _page_anchors(store, paper_id)
    seen: dict[str, str] = {}
    parts: list[str] = []
    budget = MAX_TEXT_CHARS
    for a in pages:
        loc = a.location
        klass = loc.get("page_class", "text")
        text = normalize(a.content_excerpt)
        header = f"=== PAGE {a.anchor_id} [{klass}]"
        if loc.get("needs_vision"):
            v = vision.get(a.anchor_id)
            if v is not None:
                parts.append(f"{header} (image-only; vision transcription, cite {v.anchor_id})\n{normalize(v.content_excerpt)[:MAX_PAGE_CHARS]}")
            else:
                ctx.unread_pages.append(a.anchor_id)
                parts.append(f"{header}\n[image-only page: no text layer and no transcription; its content cannot be cited]")
            continue
        if klass == "ocr_layer":
            ctx.ocr_pages.add(a.anchor_id)
            header += " (scanned page, OCR text: copy quotes exactly as shown, including OCR errors)"
        digest = hashlib.sha1(text.encode()).hexdigest()
        if len(text) > 200 and digest in seen:
            ctx.duplicate_pages[a.anchor_id] = seen[digest]
            parts.append(f"{header}\n[same text as {seen[digest]}]")
            continue
        seen[digest] = a.anchor_id
        if len(text) > MAX_PAGE_CHARS:
            ctx.truncated.append(a.anchor_id)
            text = text[:MAX_PAGE_CHARS] + " [...page truncated]"
        if budget - len(text) < 0:
            ctx.truncated.append(a.anchor_id)
            parts.append(f"{header}\n[omitted: prompt budget reached]")
            continue
        budget -= len(text)
        parts.append(f"{header}\n{text}")
    return "\n\n".join(parts)


def build_docs_block(store: EvidenceStore, paper_id: str, budget: int = MAX_DOCS_CHARS) -> str:
    """The folder's documents by line (cite `<paper>:<file>:L<n>`).

    A document unpacked from a supplied archive is read where ingestion put it. Very long lines are cut, each document
    stops after MAX_DOC_CHARS and the whole block after `budget` characters, naming what it left out; a document that
    cannot be read is skipped, so one bad file never costs the paper its review."""
    index = store.indexes[paper_id]
    parts, left_out, total = [], [], 0
    docs = sorted((f for f in index.files if f.kind == "doc"),  # READMEs describe the data: they go first
                  key=lambda f: not Path(f.source_path).name.lower().startswith("readme"))
    for f in docs:
        if total >= budget:
            left_out.append(f.source_path)
            continue
        try:
            lines = read_text_lines(f.on_disk(index.root_dir))
        except (OSError, ValueError):
            continue
        body, used = [], 0
        for i, line in enumerate(lines, start=1):
            if used > min(MAX_DOC_CHARS, budget - total):
                body.append(f"[... {len(lines) - i + 1} more lines]")
                break
            body.append(f"L{i}: {line[:MAX_DOC_LINE_CHARS]}")
            used += len(body[-1]) + 1
        total += used
        parts.append(f"=== DOCUMENT {paper_id}:{f.source_path} (cite lines as {paper_id}:{f.source_path}:L<n>)\n" + "\n".join(body))
    if left_out:
        shown = ", ".join(left_out[:10]) + (f" and {len(left_out) - 10} more" if len(left_out) > 10 else "")
        parts.append(f"[documents not shown, over the length budget: {shown}]")
    return "\n\n".join(parts)


def build_code_block(store: EvidenceStore, paper_id: str, budget: int = MAX_CODE_CHARS) -> str:
    """The supplied analysis code as text, so tests can follow the authors' filters and model choices.

    Scripts are listed by line (cite `<paper>:<file>:L<n>`), notebooks by code cell (cite the cell anchor). Blank
    lines are dropped and long lines cut; the block stops at `budget` characters and says what it left out.
    """
    index = store.indexes[paper_id]
    cells: dict[str, list] = {}
    for a in index.anchors:
        if a.source_type == "code_line" and a.location.get("cell"):
            cells.setdefault(a.source_path, []).append(a)
    parts, left_out = [], []
    for f in index.files:
        if f.kind != "code":
            continue
        if budget <= 0:
            left_out.append(f.source_path)
            continue
        if f.source_path in cells:
            head = f"=== CODE {paper_id}:{f.source_path} (notebook; cite a cell by its anchor)"
            items = [(f"--- {a.anchor_id} (lines {a.location.get('start_line')}-{a.location.get('end_line')})",
                      [ln for ln in a.content_excerpt.splitlines() if ln.strip()]) for a in sorted(cells[f.source_path], key=lambda a: a.location["cell"])]
            body = []
            for label, lines in items:
                body.append(label)
                body.extend(ln[:MAX_CODE_LINE_CHARS] for ln in lines)
        else:
            head = f"=== CODE {paper_id}:{f.source_path} (cite lines as {paper_id}:{f.source_path}:L<n>)"
            try:
                lines = read_text_lines(Path(index.root_dir) / f.source_path)
            except (OSError, ValueError):
                continue
            body = [f"L{i}: {ln[:MAX_CODE_LINE_CHARS]}" for i, ln in enumerate(lines, start=1) if ln.strip()]
        kept, used = [], len(head)
        for ln in body:
            if used + len(ln) > budget:
                kept.append(f"[... {len(body) - len(kept)} more lines not shown]")
                break
            kept.append(ln)
            used += len(ln) + 1
        budget -= used
        parts.append(head + "\n" + "\n".join(kept))
    if left_out:
        parts.append(f"[code files not shown: {', '.join(left_out)}]")
    return "\n\n".join(parts)


SAMPLE_CHARS = 30


def _fmt_sample(sample: list[Any]) -> str:
    """Three example cells; a longer text is cut and marked with '...' so a selector built from it is known to be a
    prefix (row selectors accept a unique prefix)."""
    def one(s: Any) -> str:
        if isinstance(s, float):
            return f"{s:.6g}"
        text = str(s)
        return text if len(text) <= SAMPLE_CHARS else text[:SAMPLE_CHARS].rstrip() + "..."
    return ", ".join(one(s) for s in sample[:3])


def _sheet_entry(anchor_id: str, loc: dict[str, Any], kind: str, max_cols: int) -> str:
    title = ""
    for prev in loc.get("preview", []):
        if prev["row"] in loc.get("title_rows", []):
            title = next((str(c) for c in prev["cells"] if c), "")
            break
    head = (f"TABLE {anchor_id}  [{kind}; data rows {loc.get('data_start_row')}-{loc.get('data_end_row')}, "
            f"header row {loc.get('header_row')}]")
    lines = [head]
    if title:
        lines.append(f"  title: {title[:200]}")
    legend = loc.get("qualifier_legend") or []
    if legend:
        lines.append("  qualifier legend: " + "; ".join(f"{lc['symbol']} = {lc['qualifier']} ({lc['cell']})" for lc in legend))
    if loc.get("qualifier_counts"):
        lines.append(f"  qualified cells: {loc['qualifier_counts']}")
    cols = [c for c in loc.get("columns", []) if c.get("n_values") or c.get("header")]  # drop empty spacer columns
    shown = cols if len(cols) <= max_cols else cols[: max_cols - 5] + cols[-5:]
    group = object()
    for c in shown:
        if c.get("group") != group:
            group = c.get("group")
            if group:
                lines.append(f"  [column block: {group}]")
        kind_s = "numeric" if c["n_numeric"] >= max(1, c["n_text"]) else "text"
        header = c.get("header") or ""
        lines.append(f"   {c['col']} \"{header}\" {kind_s} ({c['n_values']} values) e.g. {_fmt_sample(c.get('sample', []))}")
    if len(cols) > len(shown):
        lines.append(f"   ... {len(cols) - len(shown)} more columns not shown")
    return "\n".join(lines)


def _rdata_entry(anchor_id: str, loc: dict[str, Any]) -> str:
    lines = [f"TABLE {anchor_id}  [R {loc.get('type')}; {loc.get('n_rows')} rows]"]
    for c in loc.get("columns", []):
        levels = c.get("levels") or c.get("top_levels") or {}
        extra = f" levels e.g. {', '.join(list(map(str, levels))[:5])}" if levels else ""
        rng = f" range {c.get('min')}..{c.get('max')}" if "min" in c else ""
        lines.append(f"   \"{c['name']}\" {c['dtype']}{extra}{rng}")
    for col, info in (loc.get("composite_ids") or {}).items():
        lines.append(f"   note: \"{col}\" holds composite IDs split into {info['parsed_columns']} (use those for filtering by symbol)")
    return "\n".join(lines)


def build_manifest(store: EvidenceStore, paper_id: str, max_cols: int = 60) -> str:
    index = store.indexes[paper_id]
    entries = []
    for a in index.anchors:
        loc = a.location
        if a.source_type == "excel_sheet" and "columns" in loc and loc.get("data_start_row"):
            entries.append((a.anchor_id, loc, "sheet"))
        elif a.source_type == "csv" and a.anchor_id == f"{paper_id}:{a.source_path}" and "columns" in loc:
            entries.append((a.anchor_id, loc, "csv"))
        elif a.source_type == "rdata_object" and loc.get("type") == "data.frame":
            entries.append((a.anchor_id, loc, "rdata"))
    for cols in (max_cols, 25, 12):
        out = [(_rdata_entry(i, loc) if k == "rdata" else _sheet_entry(i, loc, k, cols)) for i, loc, k in entries]
        text = "\n\n".join(out)
        if len(text) <= MAX_MANIFEST_CHARS:
            return text
    return text[:MAX_MANIFEST_CHARS] + "\n[manifest truncated]"


def build_context(store: EvidenceStore, paper_id: str) -> PaperContext:
    ctx = PaperContext(paper_id=paper_id, text_block="", manifest_block="")
    ctx.text_block = build_text_block(store, paper_id, ctx)
    docs = build_docs_block(store, paper_id)
    if docs:
        ctx.text_block += "\n\n" + docs
    ctx.manifest_block = build_manifest(store, paper_id) or "(no tabular data supplied)"
    ctx.code_block = build_code_block(store, paper_id)
    return ctx
