"""One self-contained HTML page for a run: every verdict, and behind every citation the page text, table cell, code
line or computation receipt it points to.

Like the Markdown views, the page is rendered from the files a run writes (the JSON dossiers, the collection summary,
run_report.json, the evidence index and the saved receipts) and adds nothing about the papers. It is deterministic,
needs no network (a Content-Security-Policy forbids loading anything), and works without JavaScript; a few lines of
script only add the verdict filter and the expand-all button. Paper text is untrusted, so every string is escaped.

    uv run review-report <output dir>      # (re)build <output dir>/report.html from a finished run
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

from reviewer.adjudication.formatting import fmt_value
from reviewer.adjudication.models import Assertion, ClaimItem, ClaimVerdict, CollectionSummary, PaperDossier
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.receipts import ExecutionReceipt
from reviewer.linker.citations import LinkContext
from reviewer.sources import STATUS_WORDS, _where_anchor, _where_inputs, firewall_sentence

REPORT_NAME = "report.html"
ARTIFACTS = "_artifacts"
VERDICTS = ("Verified", "Contradicted", "Cannot be assessed")
VERDICT_CLASS = {"Verified": "ok", "Contradicted": "bad", "Cannot be assessed": "na"}
SCOPE_LABEL = {"raw_reproduction": "raw-data reproduction", "summary_arithmetic": "summary-level arithmetic",
               "static_inspection": "static inspection only", "unassessable": "not assessable"}
ROLE_LABEL = {"direct_measurement": "measurement", "method_definition": "method", "computed_receipt": "computation",
              "erratum_notice": "erratum", "absence_of_evidence": "not found"}
WINDOW = 420  # characters of page text shown on each side of a highlighted quote
PLAIN_EXCERPT = 900
METADATA_CHARS = 3000
_MATCHED = {"exact_match", "tolerance_match"}
_FAILED = {"mismatch", "direction_reversed"}


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


# ------------------------------------------------------------------ excerpts


def _find(text: str, quote: str) -> tuple[int, int] | None:
    """Span of `quote` in `text`: exact (ignoring case), else word by word across any punctuation or line breaks."""
    if not quote or not text:
        return None
    at = text.casefold().find(quote.casefold())
    if at >= 0:
        return at, at + len(quote)
    words = re.findall(r"\w+", quote)
    if len(words) < 3:
        return None
    m = re.search(r"\W+".join(map(re.escape, words[:60])), text, flags=re.IGNORECASE)
    return (m.start(), m.end()) if m else None


_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?![\w])")


def numbers_in(statement: str) -> list[str]:
    """Numbers a statement prints (two characters or more), as written, for marking them in the cited text."""
    return list(dict.fromkeys(n for n in _NUMBER.findall(statement or "") if len(n) >= 2))


def _spans(text: str, numbers: list[str]) -> list[tuple[int, int]]:
    out = []
    for n in numbers:
        out += [(m.start(), m.end()) for m in re.finditer(r"(?<![\d.,])" + re.escape(n) + r"(?![\d])", text)]
    return sorted(set(out))


def highlight(text: str, quote: str | None, numbers: Iterable[str] = ()) -> str:
    """Escaped excerpt of `text`: a window around the quote with the quote marked; failing that, around the first of
    the statement's numbers printed there, with each of them marked; failing that, the beginning of the text."""
    text = text or ""
    span = _find(text, quote or "")
    if span is not None:
        lo, hi = max(0, span[0] - WINDOW), min(len(text), span[1] + WINDOW)
        marks = [span]
    else:
        marks = _spans(text, list(numbers))
        if not marks:
            return esc(text[:PLAIN_EXCERPT]) + ("&hellip;" if len(text) > PLAIN_EXCERPT else "")
        lo, hi = max(0, marks[0][0] - WINDOW), min(len(text), marks[0][1] + WINDOW)
        marks = [m for m in marks if m[0] >= lo and m[1] <= hi]
    out, at = ["&hellip;" if lo else ""], lo
    for s, e in marks:
        if s < at:
            continue
        out += [esc(text[at:s]), "<mark>", esc(text[s:e]), "</mark>"]
        at = e
    out += [esc(text[at:hi]), "&hellip;" if hi < len(text) else ""]
    return "".join(out)


# ------------------------------------------------------------------ citations


def _kind(eid: str, anchor) -> str:
    if anchor is None:
        return "id"
    return {"pdf_text": "page", "supplement_pdf": "page", "pdf_vision": "image", "excel_cell": "cell",
            "excel_sheet": "table", "csv": "table", "rdata_object": "table", "doc_text": "text",
            "code_line": "code"}.get(anchor.source_type, "file")


def _number(value: Any, scale: str = "raw") -> str:
    try:
        return fmt_value(value, scale)
    except Exception:
        return str(value)[:80]


def _receipt_panel(r: ExecutionReceipt, ctx: LinkContext) -> tuple[str, str]:
    op = r.computed_metadata.get("operation") or ("supplied code" if r.lane != "builtin_operator" else "operator")
    scale = r.computed_metadata.get("scale", "raw")
    label = f"{r.test_id} · {op}"
    rows = [("Test", f"{r.test_id} ({op})"), ("Inputs", _where_inputs(r.input_anchors, ctx) if r.input_anchors else "none")]
    if r.status == "ok":
        rows.append(("Recomputed", _number(r.computed_value, scale)))
        label += f" = {_short_value(r.computed_value, scale)}"
    else:
        rows.append(("Did not run", f"{r.reason or r.status}: {(r.stderr or '')[:400]}"))
        label += " (did not run)"
    rows.append(("Code hash", r.code_hash[:16]))
    body = ['<dl class="kv">'] + [f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in rows] + ["</dl>"]
    script = r.computed_metadata.get("code")
    if r.lane == "checked_code" and isinstance(script, str):
        body.append("<p>Script written by the compiler (checked, run in a separate process; it can confirm a printed "
                    "value but never refute one):</p>")
        body.append(f'<pre class="code">{esc(script[:4000])}</pre>')
    comps = ctx.comparisons.get(r.run_id, [])
    if comps:
        body.append('<table class="cmp"><thead><tr><th>Printed</th><th>Where printed</th><th>Outcome</th><th>Note</th>'
                    '</tr></thead><tbody>')
        for c in comps:
            anchor = ctx.store.resolve(c.reported_anchor)
            where = _where_anchor(c.reported_anchor, anchor.source_path) if anchor is not None else c.reported_anchor
            cls = "ok" if c.match_status in _MATCHED else "bad" if c.match_status in _FAILED else "na"
            body.append(f'<tr><td class="num">{esc(_printed(c.reported_value))}</td><td>{esc(where)}</td>'
                        f'<td><span class="pill {cls}">{esc(STATUS_WORDS.get(c.match_status, c.match_status))}</span></td>'
                        f'<td>{esc(c.notes[:600])}</td></tr>')
        body.append("</tbody></table>")
    meta = json.dumps(r.computed_metadata, indent=1, default=str, ensure_ascii=False)
    if len(meta) > METADATA_CHARS:
        meta = meta[:METADATA_CHARS] + "\n..."
    body.append(f"<details class=\"raw\"><summary>Full receipt</summary><pre>{esc(meta)}</pre></details>")
    return label, "".join(body)


def _short_value(value: Any, scale: str) -> str:
    s = _number(value, scale)
    return s if len(s) <= 28 else s[:25] + "..."


def _printed(v: Any) -> str:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)[:80]
    return f"{v:g}"


def cite(eid: str, ctx: LinkContext, quote: str | None = None, numbers: Iterable[str] = ()) -> str:
    """A citation chip that opens onto what the id points to."""
    try:
        if eid in ctx.receipts:
            label, body = _receipt_panel(ctx.receipts[eid], ctx)
            kind = "test"
        else:
            anchor = ctx.store.resolve(eid)
            kind = _kind(eid, anchor)
            if anchor is None:
                label, body = eid, '<p class="muted">This id is not in the evidence index.</p>'
            else:
                label = _where_anchor(eid, anchor.source_path)
                body = (f'<p class="where">{esc(label)}</p><blockquote class="excerpt">'
                        f'{highlight(anchor.content_excerpt, quote, numbers)}</blockquote>')
    except Exception:  # a reader aid never blocks the report
        kind, label, body = "id", eid, ""
    return (f'<details class="cite"><summary><span class="k {kind}">{esc(kind)}</span>{esc(label)}</summary>'
            f'<div class="panel"><p class="eid">{esc(eid)}</p>{body}</div></details>')


def _cites(ids: Iterable[str], ctx: LinkContext, quote: str | None = None, numbers: Iterable[str] = ()) -> str:
    chips = "".join(cite(e, ctx, quote, numbers) for e in dict.fromkeys(ids))
    return f'<div class="cites">{chips}</div>' if chips else ""


def _assertions(items: list[Assertion], ctx: LinkContext, empty: str = "") -> str:
    if not items:
        return f'<p class="muted">{esc(empty)}</p>' if empty else ""
    out = ['<ul class="assertions">']
    for a in items:
        role = ROLE_LABEL.get(a.evidence_role, a.evidence_role.replace("_", " "))
        quote = f'<blockquote class="quote">{esc(a.quote.strip()[:400])}</blockquote>' if a.quote else ""
        out.append(f'<li><p><span class="role">{esc(role)}</span>{esc(a.text)}</p>{quote}{_cites(a.evidence_ids, ctx, a.quote, numbers_in(a.text))}</li>')
    return "".join(out) + "</ul>"


# ------------------------------------------------------------------ sections


def badge(verdict: str) -> str:
    return f'<span class="badge {VERDICT_CLASS.get(verdict, "na")}">{esc(verdict)}</span>'


def _counts(d: PaperDossier) -> dict[str, int]:
    return {v: sum(1 for c in d.evidence_check if c.verdict == v) for v in VERDICTS}


def _tally(counts: dict[str, int]) -> str:
    return "".join(f'<span class="tally {VERDICT_CLASS[v]}" title="{esc(v)}">{counts[v]}</span>' for v in VERDICTS)


def _claim(c: ClaimItem | None, v: ClaimVerdict, ctx: LinkContext, pid: str) -> str:
    receipts = [r.run_id for r in ctx.receipts.values()
                if r.test_id in v.test_ids and ctx.receipt_paper.get(r.run_id) == pid and r.claim_id in (None, v.claim_id)]
    checks = (f'<div class="checks"><h5>Checks behind this verdict</h5>{_cites(sorted(receipts), ctx)}</div>'
              if receipts else "")
    where = _cites(c.evidence_ids, ctx, c.quote, numbers_in(c.statement)) if c else ""
    return (f'<article class="claim" data-verdict="{esc(v.verdict)}" id="{esc(pid)}-c{v.claim_id}">'
            f'<header><span class="cid">Claim {v.claim_id}</span>{badge(v.verdict)}'
            f'<span class="scope">{esc(SCOPE_LABEL.get(v.verification_scope, v.verification_scope))}</span></header>'
            f'<p class="statement">{esc(c.statement if c else "")}</p>{where}'
            f'<p class="rationale">{esc(v.rationale)}</p>{_assertions(v.assertions, ctx)}{checks}</article>')


def _fold(title: str, inner: str, count: int, open_: bool = False) -> str:
    return (f'<details class="fold"{" open" if open_ else ""}><summary>{esc(title)} <span class="count">{count}</span>'
            f'</summary><div class="fold-body">{inner}</div></details>')


def paper_section(d: PaperDossier, ctx: LinkContext, stats: dict[str, Any] | None, firewall: dict | None) -> str:
    claims = {c.claim_id: c for c in d.main_claims}
    r = d.recommendation
    meta = []
    if stats:
        if stats.get("seconds") is not None:
            meta.append(f"{stats['seconds']:.0f} s")
        if stats.get("estimated_usd") is not None:
            meta.append(f"${stats['estimated_usd']:.4f}")
        if stats.get("llm_calls") is not None:
            meta.append(f"{stats['llm_calls']} model calls")
    out = [f'<section class="paper" id="{esc(d.paper_id)}"><header class="paper-head">'
           f'<p class="pid">{esc(d.paper_id)}</p><h2>{esc(d.title or d.paper_id)}</h2>'
           f'<div class="headline"><span class="decision">{esc(r.decision)}</span>'
           f'<span class="muted">confidence {esc(r.confidence)}</span>{_tally(_counts(d))}'
           f'<span class="muted">{esc(" · ".join(meta))}</span></div></header>']
    if d.degraded:
        out.append('<p class="warn">Degraded review: part of the pipeline did not complete for this paper, so the dossier '
                   'was assembled from deterministic checks only.</p>')
    out.append(f'<p class="summary">{esc(d.summary)}</p>')
    note = firewall_sentence(firewall)
    if note:
        out.append(f'<p class="firewall">{esc(note.replace("**", ""))}</p>')
    out.append('<div class="claims">')
    out += [_claim(claims.get(v.claim_id), v, ctx, d.paper_id) for v in sorted(d.evidence_check, key=lambda v: v.claim_id)]
    out.append("</div>")
    dc, rg = d.data_and_code_check, d.reporting_gaps
    out.append(_fold("Data and code check",
                     "<h4>Verified</h4>" + _assertions(dc.verified, ctx, "None.")
                     + "<h4>Failed</h4>" + _assertions(dc.failed, ctx, "None.")
                     + "<h4>Could not be run</h4>" + _assertions(dc.could_not_be_run, ctx, "None."),
                     len(dc.verified) + len(dc.failed) + len(dc.could_not_be_run)))
    out.append(_fold("Reporting gaps",
                     "<h4>Documented problems</h4>" + _assertions(rg.documented_problems, ctx, "None.")
                     + "<h4>Missing information</h4>" + _assertions(rg.missing_information, ctx, "None."),
                     len(rg.documented_problems) + len(rg.missing_information), open_=bool(rg.documented_problems)))
    qs = "".join(f"<li>{esc(q)}</li>" for q in d.questions_for_authors)
    out.append(_fold("Questions for the authors", f"<ol>{qs}</ol>" if qs else '<p class="muted">None.</p>',
                     len(d.questions_for_authors)))
    out.append(f'<div class="recommendation"><h4>Recommendation: {esc(r.decision)} '
               f'<span class="muted">(confidence {esc(r.confidence)})</span></h4><p>{esc(r.justification)}</p></div>')
    return "".join(out) + "</section>"


def collection_section(cs: CollectionSummary, ctx: LinkContext, firewall: dict | None) -> str:
    out = ['<section class="paper" id="collection"><header class="paper-head"><p class="pid">collection</p>'
           '<h2>Across the collection</h2></header>']
    note = firewall_sentence(firewall)
    if note:
        out.append(f'<p class="firewall">{esc(note.replace("**", ""))}</p>')
    for title, items, empty in (
        ("Conflicting findings", cs.conflicting_findings, "No conflicting findings were established from the supplied evidence."),
        ("Studies that share data", cs.shared_data, "No shared dataset was detected."),
        ("Related topics without shared data", cs.shared_topics, "None identified."),
        ("Further evidence needed", cs.further_evidence_needed, "None identified."),
    ):
        out.append(f"<h3>{esc(title)}</h3>" + _assertions(items, ctx, empty))
    return "".join(out) + "</section>"


def _overview(dossiers: list[PaperDossier], report: dict[str, Any]) -> str:
    papers = report.get("papers") or {}
    rows = []
    for d in dossiers:
        st = papers.get(d.paper_id) or {}
        secs = f"{st['seconds']:.0f} s" if st.get("seconds") is not None else ""
        usd = f"${st['estimated_usd']:.4f}" if st.get("estimated_usd") is not None else ""
        rows.append(f'<tr><td><a href="#{esc(d.paper_id)}">{esc(d.title or d.paper_id)}</a>'
                    f'<div class="pid">{esc(d.paper_id)}</div></td><td>{_tally(_counts(d))}</td>'
                    f'<td>{esc(d.recommendation.decision)}</td><td class="num">{esc(secs)}</td><td class="num">{esc(usd)}</td></tr>')
    return ('<table class="overview"><thead><tr><th>Paper</th><th>Verified · Contradicted · Cannot be assessed</th>'
            '<th>Recommendation</th><th>Time</th><th>Cost</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>")


def _run_facts(dossiers: list[PaperDossier], report: dict[str, Any]) -> str:
    totals = {v: sum(_counts(d)[v] for d in dossiers) for v in VERDICTS}
    fw = report.get("firewall") or {}
    checked = sum((f or {}).get("checked", 0) for f in fw.values()) + ((report.get("collection") or {}).get("firewall") or {}).get("checked", 0)
    main = (report.get("models") or {}).get("main") or {}
    model = f"{main.get('provider', '')} {main.get('model', '')}".strip() if main else "no language model"
    cost = report.get("estimated_usd")
    facts = [("Papers", str(len(dossiers))), ("Claims", str(sum(totals.values())))]
    facts += [(v, str(totals[v])) for v in VERDICTS]
    if report.get("wall_seconds") is not None:
        facts.append(("Run time", f"{report['wall_seconds']:.0f} s"))
    facts.append(("Estimated cost", "n/a" if cost is None else f"${cost:.4f}"))
    if checked:
        facts.append(("Statements citation-checked", str(checked)))
    facts.append(("Model", model or "n/a"))
    cls = {**{v: VERDICT_CLASS[v] for v in VERDICTS}, "Model": "wide"}
    return '<dl class="facts">' + "".join(
        f'<div class="fact {cls.get(k, "")}"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in facts) + "</dl>"


# ------------------------------------------------------------------ page

CSS = """
:root{--bg:#f6f6f3;--card:#fff;--ink:#1b1c1e;--muted:#62666d;--line:#e2e2dc;--soft:#f1f1ec;--accent:#2b5c8a;
--ok:#1a7347;--ok-bg:#e3f2e9;--bad:#b1261c;--bad-bg:#fbe8e5;--na:#7c5a06;--na-bg:#faf1dc;--mark:#fff1a8}
@media (prefers-color-scheme:dark){:root{--bg:#141517;--card:#1c1d20;--ink:#e8e8e6;--muted:#a1a4aa;--line:#2e3035;
--soft:#232428;--accent:#7fb0e0;--ok:#6fd19c;--ok-bg:#183626;--bad:#ff8e84;--bad-bg:#3d1c19;--na:#e9c46a;--na-bg:#36301b;
--mark:#5c5216}}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}main{max-width:1100px;margin:0 auto;padding:0 20px 80px}
.top{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 92%,transparent);backdrop-filter:blur(6px);
border-bottom:1px solid var(--line)}
.top-inner{max-width:1100px;margin:0 auto;padding:10px 20px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.top h1{font-size:16px;margin:0 auto 0 0;letter-spacing:.01em}
.filters button,.tool{font:inherit;font-size:13px;border:1px solid var(--line);background:var(--card);color:var(--ink);
border-radius:999px;padding:4px 12px;cursor:pointer}
.filters button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.intro{padding:28px 0 8px}.intro p{color:var(--muted);max-width:780px;margin:6px 0}
.facts{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:18px 0}
.fact{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.fact dt{font-size:12px;color:var(--muted)}.fact dd{margin:2px 0 0;font-size:20px;font-weight:600;font-variant-numeric:tabular-nums}
.fact.wide{grid-column:span 2}.fact.wide dd{font-size:16px}.fact.ok dd{color:var(--ok)}.fact.bad dd{color:var(--bad)}.fact.na dd{color:var(--na)}
table{border-collapse:collapse;width:100%}
.overview{background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;margin:8px 0 28px}
.overview th,.overview td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
.overview th{font-size:12px;color:var(--muted);font-weight:600;background:var(--soft)}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pid{font:12px ui-monospace,"Cascadia Mono",Consolas,monospace;color:var(--muted);margin:0}
.tally{display:inline-block;min-width:26px;text-align:center;border-radius:6px;padding:1px 6px;margin-right:4px;
font-weight:600;font-variant-numeric:tabular-nums;font-size:13px}
.tally.ok,.badge.ok,.pill.ok{background:var(--ok-bg);color:var(--ok)}
.tally.bad,.badge.bad,.pill.bad{background:var(--bad-bg);color:var(--bad)}
.tally.na,.badge.na,.pill.na{background:var(--na-bg);color:var(--na)}
.paper{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px 24px;margin:22px 0}
.paper-head h2{margin:2px 0 8px;font-size:21px;line-height:1.3}
.headline{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.decision{font-weight:700}.muted{color:var(--muted)}
.summary{margin:14px 0 6px}.firewall{font-size:13px;color:var(--muted);border-left:3px solid var(--line);padding-left:10px}
.warn{background:var(--na-bg);color:var(--na);padding:8px 12px;border-radius:8px}
.claim{border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:12px 0;background:var(--card)}
.claim header{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.cid{font-weight:700}.badge{border-radius:999px;padding:2px 10px;font-size:13px;font-weight:600}
.scope{font-size:12px;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:1px 8px}
.statement{font-weight:600;margin:10px 0 4px}.rationale{margin:8px 0}
.assertions{margin:6px 0 0;padding-left:18px}.assertions li{margin:8px 0}.assertions p{margin:0}
.role{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin-right:8px}
blockquote{margin:6px 0;padding:6px 12px;border-left:3px solid var(--line);color:var(--muted)}
.cites{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
.cite{border:1px solid var(--line);border-radius:8px;background:var(--soft);max-width:100%}
.cite[open]{flex-basis:100%;background:var(--card)}
.cite summary{cursor:pointer;list-style:none;padding:3px 9px;font-size:13px;display:flex;gap:6px;align-items:center}
.cite summary::-webkit-details-marker{display:none}
.k{font:600 10px ui-monospace,Consolas,monospace;text-transform:uppercase;border-radius:4px;padding:1px 5px;
background:var(--line);color:var(--ink)}
.k.test{background:var(--accent);color:var(--card)}
.panel{padding:4px 12px 12px;border-top:1px solid var(--line)}
.eid{font:11px ui-monospace,Consolas,monospace;color:var(--muted);word-break:break-all;margin:6px 0}
.where{font-size:13px;margin:4px 0;font-weight:600}
.excerpt{white-space:pre-wrap;font-size:13.5px;color:var(--ink);max-height:340px;overflow:auto;background:var(--soft);border-radius:6px}
mark{background:var(--mark);color:inherit;padding:0 1px;border-radius:2px}
.kv{display:grid;grid-template-columns:max-content 1fr;gap:3px 14px;font-size:13.5px;margin:8px 0}
.kv dt{color:var(--muted)}.kv dd{margin:0;word-break:break-word}
.cmp{font-size:13px;margin:8px 0}.cmp th,.cmp td{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}
.cmp th{color:var(--muted);font-weight:600}.pill{border-radius:999px;padding:1px 8px;white-space:nowrap;font-size:12px}
.raw summary{cursor:pointer;font-size:12px;color:var(--muted)}
pre{font:12px/1.45 ui-monospace,Consolas,monospace;background:var(--soft);padding:10px;border-radius:6px;overflow:auto;max-height:320px}
.checks h5{margin:10px 0 2px;font-size:12px;color:var(--muted);font-weight:600}
.fold{border-top:1px solid var(--line);padding:8px 0}.fold>summary{cursor:pointer;font-weight:600}
.count{font-weight:400;color:var(--muted);font-size:13px}
.fold-body h4{margin:12px 0 4px;font-size:14px}.recommendation{border-top:1px solid var(--line);margin-top:8px}
.recommendation h4{margin:12px 0 4px}
body[data-filter="Verified"] .claim:not([data-verdict="Verified"]),
body[data-filter="Contradicted"] .claim:not([data-verdict="Contradicted"]),
body[data-filter="Cannot be assessed"] .claim:not([data-verdict="Cannot be assessed"]){display:none}
footer{color:var(--muted);font-size:13px;max-width:780px}
@media print{.top{position:static}.cite .panel{display:block}}
"""

JS = """
(function(){var b=document.body,f=document.querySelectorAll('.filters button');
f.forEach(function(x){x.addEventListener('click',function(){f.forEach(function(y){y.setAttribute('aria-pressed','false')});
x.setAttribute('aria-pressed','true');var v=x.getAttribute('data-v');if(v)b.setAttribute('data-filter',v);else b.removeAttribute('data-filter');});});
var t=document.getElementById('expand');if(t)t.addEventListener('click',function(){var c=document.querySelectorAll('details.cite');
var open=t.getAttribute('data-open')!=='1';c.forEach(function(d){d.open=open});t.setAttribute('data-open',open?'1':'0');
t.textContent=open?'Collapse citations':'Expand citations';});})();
"""


def render_report(dossiers: list[PaperDossier], summary: CollectionSummary | None, report: dict[str, Any],
                  store: EvidenceStore, executions: dict[str, Any]) -> str:
    """The whole page as a string (deterministic for the same inputs)."""
    dossiers = sorted(dossiers, key=lambda d: d.paper_id)
    sections = []
    papers = report.get("papers") or {}
    firewall = report.get("firewall") or {}
    for d in dossiers:
        ctx = LinkContext.for_papers(store, [d.paper_id], [executions.get(d.paper_id)])
        sections.append(paper_section(d, ctx, papers.get(d.paper_id), firewall.get(d.paper_id)))
    if summary is not None and len(dossiers) > 1:
        ctx = LinkContext.for_papers(store, [d.paper_id for d in dossiers], [executions.get(d.paper_id) for d in dossiers])
        sections.append(collection_section(summary, ctx, (report.get("collection") or {}).get("firewall")))
    filters = '<div class="filters" role="group" aria-label="Show claims">' + \
        '<button aria-pressed="true" data-v="">All</button>' + \
        "".join(f'<button aria-pressed="false" data-v="{esc(v)}">{esc(v)}</button>' for v in VERDICTS) + "</div>"
    started = report.get("started_at")
    return "".join([
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">",
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; img-src data:\">",
        "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>Review report</title>",
        f"<style>{CSS}</style></head><body>",
        f'<div class="top"><div class="top-inner"><h1>Review report</h1>{filters}'
        f'<button class="tool" id="expand" type="button">Expand citations</button></div></div><main>',
        '<div class="intro"><p>Each claim carries its verdict, how far the supplied evidence let it be checked, and the '
        'evidence behind it. Open any citation to see the page text with the quoted passage marked, the table cell or '
        'code line, or the receipt of the recomputation: the test, its inputs, the recomputed value and how it compares '
        'with the printed one.</p>'
        + (f'<p class="pid">Run started {esc(started)}</p>' if started else "") + "</div>",
        _run_facts(dossiers, report), _overview(dossiers, report), *sections,
        "<footer><p>Rendered from the run's JSON dossiers, run report, evidence index and receipts. This page adds no "
        "content about the papers; the JSON files are the record.</p></footer>",
        f"</main><script>{JS}</script></body></html>",
    ])


def write_report(out: Path, store: EvidenceStore | None = None, executions: dict[str, Any] | None = None,
                 report: dict[str, Any] | None = None) -> Path:
    """Write <out>/report.html from a run's outputs; pieces not passed in are read from disk."""
    from reviewer.pipeline import load_execution

    out = Path(out)
    artifacts = out / ARTIFACTS
    store = store or EvidenceStore.load(artifacts)
    if report is None:
        path = out / "run_report.json"
        report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    dossiers = [PaperDossier.model_validate_json(p.read_text(encoding="utf-8"))
                for p in sorted((out / "dossiers").glob("*.json"))]
    if executions is None:
        executions = {d.paper_id: load_execution(artifacts / "work" / d.paper_id, d.paper_id) for d in dossiers}
    cs_path = out / "collection_summary.json"
    summary = CollectionSummary.model_validate_json(cs_path.read_text(encoding="utf-8")) if cs_path.exists() else None
    target = out / REPORT_NAME
    target.write_text(render_report(dossiers, summary, report, store, executions), encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0], "dossiers").is_dir():
        print("usage: review-report <output dir of a finished run>", file=sys.stderr)
        return 2
    print(write_report(Path(args[0])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
