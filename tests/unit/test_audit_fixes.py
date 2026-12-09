"""Fixes for defects found by the independent citation audit (docs/citation_audit.md: B10, O1, B2, B11, B4).

Synthetic data only; every rule here is general (no paper, field or known answer is assumed):
- B10: the adjudicator saw only the first 350 characters of a page and then wrote that the page lacked values printed
  further down. Pages are now shown around what the claims need, and absence statements are checked deterministically.
- O1: a test reading a numeric column was rejected for a missing qualifier_policy even when the column holds no
  qualified (censored) cells, where every policy computes the same result.
- B2: a value cited at a whole table was re-cited at the first cell printing its number, even inside text ('11/22').
- B11: a quote from a code file was cited at the whole file instead of its lines.
- B4: a collection-summary quote was a title line or a sentence unrelated to the assertion.
"""

from __future__ import annotations

import hashlib

import pytest

from reviewer.adjudication.collection import _heading_line, page_sentences, pick_quote
from reviewer.adjudication.models import (Assertion, ClaimItem, ClaimVerdict, DataCodeCheck, PaperDossier, Recommendation,
                                          ReportingGaps)
from reviewer.adjudication.verdicts import ADJUDICATOR_SYSTEM, PAGE_EXCERPT_BUDGET, _catalogue
from reviewer.compiler.claims import CompiledClaim, CompiledPaper
from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.validation import SpecValidator, locate_in_table, reanchor_reported, validate_reported
from reviewer.evidence.models import EvidenceAnchor, SourceFile
from reviewer.evidence.quotes import locate_quote, narrow_to_lines
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.executor import execute_spec
from reviewer.execution.receipts import ReportedValue
from reviewer.ingestion.table_loader import profile_csv
from reviewer.linker.citations import LinkContext, absence_errors, focused_excerpt
from reviewer.linker.grounding import FirewallReport, Item, firewall_dossier, run_firewall
from tests.synthetic_store import P2, PID, TRIAL_ANCHOR, build_store

DEFINITIONS = ("Model. Let r(t) denote the short rate and let the state follow a diffusion with drift mu and volatility "
               "sigma. The representative agent maximizes expected discounted utility over an infinite horizon. ") * 9
CLAIM_QUOTE = "The long-run rate is 4.6% in the base case, 3.7% under easing and 7.3% under tightening."
LONG_PAGE = DEFINITIONS + "Results. " + CLAIM_QUOTE + " Prices of the benefit rise from 0.093 to 0.165 under easing."
P3 = f"{PID}:paper.pdf:p3"

CODE = [f"# line {i}" for i in range(1, 12)] + [
    "x0 = np.zeros(4)",     # L12
    "x0[1] = 100.0",        # L13
    "x0[2] = 100.0",        # L14
    "x0[3] = 100.0",        # L15
] + [f"step_{i} = {i}" for i in range(16, 30)] + ["benefit_price = 0.093  # base case"]  # L30
CODE_ANCHOR = f"{PID}:code/analysis.py"

GENES_CSV = ("item,part_count,part_pct,other_count,other_pct,any_pct\n"
             "Alpha,0/22,0,11/22,50,50\n"      # L2: '11/22' is text, not the number 11
             "Beta,37/105,35,1/22,5,40\n"      # L3
             "Gamma,12/105,11,0/22,0,11\n"     # L4: 11 printed twice, both numeric
             "Delta,8/105,8,0/22,0,8\n"        # L5
             "Zeta,4/105,4,1/22,5,9\n")        # L6: 5 again (also in L3)
GENES_ANCHOR = f"{PID}:data/genes.csv"


def _with_files(tmp_path) -> EvidenceStore:
    """The synthetic store plus a long page, a code file and a CSV with numbers inside text cells."""
    store = build_store(tmp_path, extra_pages={3: {"text": LONG_PAGE, "page_class": "text"}})
    index = store.indexes[PID]
    root = tmp_path / PID
    (root / "code").mkdir(parents=True, exist_ok=True)
    code_path = root / "code" / "analysis.py"
    code_path.write_text("\n".join(CODE) + "\n", encoding="utf-8")
    csv_path = root / "data" / "genes.csv"
    csv_path.write_text(GENES_CSV, encoding="utf-8")
    for path, rel, kind in ((code_path, "code/analysis.py", "code"), (csv_path, "data/genes.csv", "csv")):
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        index.files.append(SourceFile(source_path=rel, kind=kind, size_bytes=path.stat().st_size, sha256=sha))
        if kind == "code":  # a code file's own anchor shows only a preview of its first lines
            index.anchors.append(EvidenceAnchor(anchor_id=CODE_ANCHOR, paper_id=PID, source_path=rel, source_type="code_line",
                                                location={"kind": "code"}, content_excerpt="\n".join(CODE[:15]), sha256=sha))
        else:
            prof = profile_csv(path, rel)
            index.anchors.append(EvidenceAnchor(anchor_id=GENES_ANCHOR, paper_id=PID, source_path=rel, source_type="csv",
                                                location={"kind": "csv", **prof}, content_excerpt="CSV", sha256=sha))
    return EvidenceStore(store.indexes, store.cache)


@pytest.fixture()
def store(tmp_path):
    return _with_files(tmp_path)


@pytest.fixture()
def ctx(store):
    return LinkContext.for_papers(store, [PID])


def _a(text: str, eids: list[str], quote: str | None = None, aid: str = "A1.L1", role: str = "direct_measurement") -> Assertion:
    return Assertion(assertion_id=aid, text=text, evidence_ids=eids, evidence_role=role, quote=quote)


# ---------------------------------------------------------------- B10: page excerpts built around the claim


def test_a_page_excerpt_is_built_around_the_claim_quote_and_values_not_the_page_start(ctx):
    assert LONG_PAGE.index("4.6%") > 1500  # the values sit far beyond the old 350-character view
    old = focused_excerpt(P3, ctx, [])
    assert "4.6%" not in old and old.startswith("Model.")  # no focus: the page start, as before
    view = focused_excerpt(P3, ctx, [CLAIM_QUOTE, "4.6%", "0.165"])
    assert "4.6%" in view and "7.3%" in view and "0.165" in view
    assert view.startswith("[...] ")  # the page start is skipped and marked
    assert len(view) <= 3 * 500 + 2 * len(" [...] ") + 12
    # a value is found as a whole number: '4.6' must not be found inside '14.6'
    assert focused_excerpt(P3, ctx, ["14.6"]) == old


def test_the_adjudicator_catalogue_shows_pages_around_their_claims_and_stays_bounded(tmp_path):
    store = _with_files(tmp_path / "one")
    ctx = LinkContext.for_papers(store, [PID])
    claim = CompiledClaim(claim_id=1, statement="The long-run rate is 4.6%.", quote=CLAIM_QUOTE, anchor=P3,
                          quote_verified=True, testable=True)
    values = [ReportedValue(claim_id=1, text=t, value=v, unit="percent", anchor=P3) for t, v in (("4.6%", 4.6), ("7.3%", 7.3))]
    compiled = CompiledPaper(paper_id=PID, claims=[claim], reported_values=values)
    entries = {e["id"]: e["excerpt"] for e in _catalogue(compiled, None, [_a("x", [P2, GENES_ANCHOR])], ctx)}
    assert "4.6%" in entries[P3] and "7.3%" in entries[P3]
    assert entries[GENES_ANCHOR] == "CSV" and entries[P2].startswith("Methods.")  # other anchors are unchanged

    # many long pages, each cited by a claim: the extra text stays within the budget (plus one page of overshoot)
    pages = {n: {"text": DEFINITIONS + f" Result {n}: the rate was {n}.5% overall. " + DEFINITIONS, "page_class": "text"}
             for n in range(10, 40)}
    big = build_store(tmp_path / "big", extra_pages=pages)
    bctx = LinkContext.for_papers(big, [PID])
    claims = [CompiledClaim(claim_id=i, statement=f"r{n}", quote=f"the rate was {n}.5% overall", anchor=f"{PID}:paper.pdf:p{n}",
                            quote_verified=True, testable=True) for i, n in enumerate(pages, start=1)]
    cat = _catalogue(CompiledPaper(paper_id=PID, claims=claims), None, [], bctx)
    extra = sum(max(0, len(e["excerpt"]) - 350) for e in cat)
    assert extra <= PAGE_EXCERPT_BUDGET + 3 * 520
    assert all(f"{n}.5%" in e["excerpt"] for n, e in zip(pages, cat))  # every page still shows its claim


def test_the_adjudicator_prompt_forbids_statements_about_its_own_excerpts():
    text = " ".join(ADJUDICATOR_SYSTEM.split())
    assert 'never "the excerpt", "the catalogue" or what you were shown' in text
    assert "never say that a page or file lacks something" in text


# ---------------------------------------------------------------- B10: absence assertions


@pytest.mark.parametrize("text,quotes,needle", [
    ("p3 does not report the 4.6% base-case rate.", [], "4.6%"),
    ("Page 3 lacks 0.165, the price under easing.", [], "0.165"),
    ("The 7.3% tightening rate is not shown on p3.", [], "7.3%"),
    ("The page shows model definitions rather than the quoted rate values.", [CLAIM_QUOTE], "claim's values"),
    ("The p3 excerpt contains no numerical result.", [], "excerpt"),
    ("The cited page excerpt contains model definitions.", [], "excerpt"),
])
def test_a_false_absence_statement_about_a_page_is_rejected(ctx, text, quotes, needle):
    errors = absence_errors(_a(text, [P3]), ctx, quotes)
    assert errors and needle in errors[0], errors


@pytest.mark.parametrize("text,eids", [
    ("p3 does not report standard errors for these rates.", [P3]),            # what is missing is not printed there
    ("p3 does not report a confidence interval for the 4.6% rate.", [P3]),    # the 4.6% is a modifier, not the missing thing
    ("p2 does not report the 4.6% rate.", [P2]),                              # true: p2 does not print it
    ("Table 1 does not include 12 participants.", [P3]),                      # counts are never 'missing numbers'
    ("p3 reports 4.6% in the base case and 7.3% under tightening.", [P3]),    # not an absence statement
    ("The model uses mortality rather than the 4.6% rate as its driver.", [P3]),  # paper content, not about a location
])
def test_true_or_non_absence_statements_are_left_alone(ctx, text, eids):
    assert absence_errors(_a(text, eids), ctx, [CLAIM_QUOTE]) == []


def test_an_absence_statement_about_a_code_file_is_checked_against_every_line(ctx):
    # the file's own anchor shows only its first 15 lines; 0.093 is set on line 30
    assert "0.093" not in ctx.store.resolve(CODE_ANCHOR).content_excerpt
    errors = absence_errors(_a("The script file does not contain the 0.093 base-case price.", [CODE_ANCHOR]), ctx)
    assert errors and "0.093" in errors[0]


def test_the_dossier_firewall_strips_false_absence_assertions_and_replaces_such_rationales(store, ctx):
    false = _a("p3 shows model definitions rather than the quoted rate values.", [P3], quote="Results.")
    true = _a("p3 does not report standard errors for the rates.", [P3], quote="Results.", aid="A1.L2")
    d = PaperDossier(
        paper_id=PID, summary="The paper reports a long-run rate.",
        main_claims=[ClaimItem(claim_id=1, statement=CLAIM_QUOTE, evidence_ids=[P3], quote=CLAIM_QUOTE)],
        evidence_check=[ClaimVerdict(claim_id=1, verdict="Cannot be assessed", verification_scope="unassessable",
                                     rationale="Not checked: the cited page excerpt contains model definitions.",
                                     assertions=[false, true])],
        data_and_code_check=DataCodeCheck(), reporting_gaps=ReportingGaps(),
        recommendation=Recommendation(decision="Major revision", confidence="Low", justification="Not all claims could be checked."))
    out, report = firewall_dossier(d, ctx, None, trusted=set(), fallback_summary="The paper reports a long-run rate.",
                                   fallback_rationale={1: "Cannot be assessed: no value was recomputed."},
                                   fallback_justification="Major revision.")
    kept = [a.assertion_id for a in out.evidence_check[0].assertions]
    assert kept == ["A1.L2"] and "claim's values" in report.stripped["A1.L1"][0]
    assert out.evidence_check[0].rationale == "Cannot be assessed: no value was recomputed."
    assert "rationale:1" in report.replaced


# ---------------------------------------------------------------- O1: qualifier_policy only where it matters


def _agg(column: str, policy=None) -> SIRTestSpec:
    return SIRTestSpec(test_id="T001", claim_id=1, operation="grouped_aggregate", input_evidence=[TRIAL_ANCHOR],
                       method_evidence=[P2], parameters={"column": column, "statistic": "mean"}, qualifier_policy=policy)


def test_a_numeric_column_without_qualified_cells_needs_no_qualifier_policy(store):
    # Score holds plain numbers only: every policy, and none, computes the same mean
    assert SpecValidator(store, PID).validate(_agg("Score")) == []
    plain, excl = execute_spec(_agg("Score"), store, PID), execute_spec(_agg("Score", "exclude_qualified"), store, PID)
    assert plain.status == "ok" and plain.computed_value == excl.computed_value


def test_a_numeric_column_with_qualified_cells_still_needs_a_qualifier_policy(store):
    # Marker holds '*0.10' (below the detection limit): the policy changes the result, so it must be chosen
    errors = SpecValidator(store, PID).validate(_agg("Marker"))
    assert any("qualifier_policy is required for numeric columns ['Marker']" in e for e in errors), errors
    assert SpecValidator(store, PID).validate(_agg("Marker", "exclude_qualified")) == []


# ---------------------------------------------------------------- B2: re-citation of a value cited at a whole table


def _rv(text, value, unit="percent", group=None) -> ReportedValue:
    return ReportedValue(claim_id=1, text=text, value=value, unit=unit, anchor=GENES_ANCHOR, group=group)


def test_recitation_prefers_the_row_or_column_that_names_the_group(store):
    # 11 is printed in L4 (twice, numeric) and inside the text '11/22' on L2: the row labelled Gamma wins
    assert reanchor_reported(_rv("11%", 11, group="Gamma part"), store).anchor == f"{GENES_ANCHOR}:L4"
    # a group that names the column, not the row: the column header decides
    assert locate_in_table(_rv("11%", 11, group="part"), store) == (True, f"{GENES_ANCHOR}:L4")


def test_recitation_prefers_numeric_cells_to_numbers_inside_text(store):
    # no group: the numeric cells (both on L4) beat the '11' inside '11/22' on L2
    assert reanchor_reported(_rv("11%", 11), store).anchor == f"{GENES_ANCHOR}:L4"


def test_an_ambiguous_recitation_keeps_the_table_anchor(store):
    # 5 is printed as a number on L3 and on L6, and nothing tells them apart: the table stays cited
    v = _rv("5%", 5)
    assert locate_in_table(v, store) == (True, None)
    assert validate_reported(v, store, PID) == []  # still printed in the table, so the value is kept
    assert reanchor_reported(v, store).anchor == GENES_ANCHOR
    assert reanchor_reported(_rv("5%", 5, group="Zeta"), store).anchor == f"{GENES_ANCHOR}:L6"


# ---------------------------------------------------------------- B11: code quotes cited at their lines


def test_a_quote_from_a_code_file_is_cited_at_its_lines(store):
    quote = "x0 = np.zeros(4)\nx0[1] = 100.0\nx0[2] = 100.0\nx0[3] = 100.0"
    assert narrow_to_lines(store, CODE_ANCHOR, quote) == f"{CODE_ANCHOR}:L12-L15"
    assert locate_quote(store, PID, quote, hint=CODE_ANCHOR) == f"{CODE_ANCHOR}:L12-L15"
    assert narrow_to_lines(store, CODE_ANCHOR, "not in the file") == CODE_ANCHOR
    assert narrow_to_lines(store, P3, CLAIM_QUOTE) == P3  # pages are left alone


def test_the_firewall_narrows_a_whole_file_citation_to_the_quoted_lines(ctx):
    a = _a("The script sets the initial state to 100.0.", [CODE_ANCHOR], quote="x0[1] = 100.0", aid="P.L1")
    out = run_firewall([Item(id="P.L1", assertion=a)], ctx, None, [], FirewallReport(), "test")
    assert out["P.L1"] is not None and out["P.L1"].evidence_ids == [f"{CODE_ANCHOR}:L13"]


# ---------------------------------------------------------------- B4: collection-summary quotes


NOTICE = ("Author Correction: Analysis of regional rainfall records\n"
          "Correction to: Journal of Examples https://doi.org/10.1000/example\n"
          "In the version of this Article originally published, the column labels of Supplementary Table 2 were reversed.\n"
          "The authors thank the editors for their help with this notice.\n"
          "This has been corrected in the online version of the Article.\n")


def test_a_collection_quote_is_the_sentence_that_says_what_the_assertion_says(tmp_path):
    store = build_store(tmp_path, extra_pages={1: {"text": NOTICE, "page_class": "text"}})
    ctx = LinkContext.for_papers(store, [PID])
    p1 = f"{PID}:paper.pdf:p1"
    a = _a(f"{PID}: the correction notice states that the labels of Supplementary Table 2 were reversed.", [p1],
           quote="Author Correction: Analysis of regional rainfall records", aid="FE7", role="erratum_notice")
    picked = pick_quote(a, ctx)
    assert picked.quote == ("In the version of this Article originally published, the column labels of Supplementary "
                            "Table 2 were reversed.")
    # nothing on the page shares a content word or number: no quote rather than an unrelated one (or the title)
    unrelated = _a("Monthly totals exceeded 812.5 mm at every station.", [p1], quote="Author Correction", aid="FE1")
    assert pick_quote(unrelated, ctx).quote is None
    # an assertion that cites no page keeps its quote
    other = _a("Allele E4 is more frequent in cases.", [f"{PID}:data/alleles.csv"], quote="E4", aid="FE2")
    assert pick_quote(other, ctx).quote == "E4"


def test_title_and_heading_lines_are_never_quoted():
    assert _heading_line("2.1 Data collection", "") and _heading_line("RESULTS", "") and _heading_line("Discussion", "")
    assert _heading_line("Effects Of Grazing On Alpine Meadow Plant Diversity", "")
    assert _heading_line("a study of meadow grazing", "effects of grazing: a study of meadow grazing")  # the paper's title
    assert not _heading_line("the sample was split into two groups and the", "")
    sents = page_sentences(NOTICE, first_page=True)
    assert not any("Author Correction" in s or "https" in s for s in sents)
    assert sents[0].startswith("In the version of this Article")
