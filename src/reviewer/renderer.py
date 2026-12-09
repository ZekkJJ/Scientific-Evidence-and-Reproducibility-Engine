"""Markdown views of dossiers and the collection summary. The JSON files are the source of truth;
these are rendered from them without adding any content about the paper. Two reader aids may be added: the
citation check's counts (from run_report.json) and a table that says where each cited id points."""

from __future__ import annotations

from reviewer.adjudication.models import Assertion, CollectionSummary, PaperDossier

SCOPE_LABEL = {"raw_reproduction": "raw-data reproduction", "summary_arithmetic": "summary-level arithmetic",
               "static_inspection": "static inspection only", "unassessable": "not assessable"}


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _ids(ids: list[str]) -> str:
    return ", ".join(f"`{i}`" for i in ids)


def _assertions(items: list[Assertion], empty: str = "None.") -> list[str]:
    if not items:
        return [f"- {empty}"]
    lines = []
    for a in items:
        line = f"- {a.text} [{_ids(a.evidence_ids)}]"
        if a.quote:
            line += f"\n  > \"{a.quote.strip()[:300]}\""
        lines.append(line)
    return lines


def _sources(rows: list[tuple[str, str, str]] | None) -> list[str]:
    if not rows:
        return []
    out = ["## Sources", "", "Where each id cited above points (receipts are the recorded runs of the tests).", "",
           "| Id | Where | What it shows |", "|---|---|---|"]
    out += [f"| `{_cell(i)}` | {_cell(where)} | {_cell(what)} |" for i, where, what in rows]
    return out + [""]


def render_dossier(d: PaperDossier, firewall_note: str = "", sources: list[tuple[str, str, str]] | None = None) -> str:
    out = [f"# Review dossier: {d.paper_id}", ""]
    if d.title:
        out += [f"**Title:** {d.title}", ""]
    if d.degraded:
        out += ["> **Degraded review.** Part of the automated pipeline did not complete for this paper; the "
                "dossier was assembled from deterministic checks only.", ""]
    out += ["## Verdict matrix", "", "| Claim | Verdict | Verification scope | Claim location |", "|---|---|---|---|"]
    claims = {c.claim_id: c for c in d.main_claims}
    for v in sorted(d.evidence_check, key=lambda v: v.claim_id):
        c = claims.get(v.claim_id)
        out.append(f"| {v.claim_id} | {v.verdict} | {SCOPE_LABEL[v.verification_scope]} | {_ids(c.evidence_ids) if c else ''} |")
    if firewall_note:
        out += ["", firewall_note]
    out += ["", "## Summary", "", d.summary, "", "## Main claims", ""]
    for c in d.main_claims:
        out.append(f"{c.claim_id}. {c.statement} [{_ids(c.evidence_ids)}]")
    out += ["", "## Evidence check", ""]
    for v in sorted(d.evidence_check, key=lambda v: v.claim_id):
        out += [f"### Claim {v.claim_id}: {v.verdict} ({SCOPE_LABEL[v.verification_scope]})", "", v.rationale, ""]
        out += _assertions(v.assertions, "No further cited evidence.")
        if v.test_ids:
            out.append(f"- Tests: {', '.join(v.test_ids)}")
        out.append("")
    out += ["## Data and code check", "", "### Verified", ""] + _assertions(d.data_and_code_check.verified)
    out += ["", "### Failed", ""] + _assertions(d.data_and_code_check.failed)
    out += ["", "### Could not be run", ""] + _assertions(d.data_and_code_check.could_not_be_run)
    out += ["", "## Reporting gaps", "", "### Documented problems", ""] + _assertions(d.reporting_gaps.documented_problems)
    out += ["", "### Missing information", ""] + _assertions(d.reporting_gaps.missing_information)
    out += ["", "## Questions for the authors", ""]
    out += [f"{i}. {q}" for i, q in enumerate(d.questions_for_authors, start=1)] or ["None."]
    r = d.recommendation
    out += ["", "## Recommendation", "", f"**{r.decision}** (confidence: {r.confidence})", "", r.justification, ""]
    out += _sources(sources)
    return "\n".join(out)


def render_collection(cs: CollectionSummary, firewall_note: str = "",
                      sources: list[tuple[str, str, str]] | None = None) -> str:
    out = ["# Collection summary", "", f"Papers reviewed: {', '.join(f'`{p}`' for p in cs.paper_ids)}", ""]
    if firewall_note:
        out += [firewall_note, ""]
    for title, items, empty in (
        ("Conflicting findings", cs.conflicting_findings, "No conflicting findings were established from the supplied evidence."),
        ("Studies that share data", cs.shared_data, "No shared dataset was detected (no identical files or common dataset identifiers)."),
        ("Related topics without shared data", cs.shared_topics, "None identified."),
        ("Further evidence needed", cs.further_evidence_needed, "None identified."),
    ):
        out += [f"## {title}", ""] + _assertions(items, empty) + [""]
    out += _sources(sources)
    return "\n".join(out)
