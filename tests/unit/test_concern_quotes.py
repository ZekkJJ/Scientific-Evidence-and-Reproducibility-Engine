"""A problem that involves several places is quoted at each, so the citation check can see every number it states;
and a problem the adjudicating model restates in other words is listed once. Synthetic data only."""

from __future__ import annotations

from types import SimpleNamespace

from reviewer.adjudication.facts import FactBook, documented_problems
from reviewer.adjudication.models import Assertion
from reviewer.compiler.methodology import compile_paper
from reviewer.linker.citations import LinkContext, check_assertion, evidence_excerpt
from reviewer.linker.grounding import FirewallReport, Item, distinct, run_firewall
from tests.m4_helpers import RoutedLLM, compile_draft, synthetic_store
from tests.synthetic_store import P1, P2, PID

TWO_PLACES = {"kind": "methods", "anchor": P1, "quote": "In total 6 of 10 treated patients responded.",
              "description": "The pooled count (6 of 10 responders) and the median of the three sites are different "
                             "estimators of the response rate.",
              "more": [{"quote": "summarized as the median across the three sites", "anchor": P2},
                       {"quote": "this sentence is not in the paper", "anchor": P2}]}


def test_a_concern_is_cited_at_every_place_it_quotes_and_keeps_numbers_from_each(tmp_path):
    store = synthetic_store(tmp_path)
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": compile_draft(PID, concerns=[TWO_PLACES]),
                                                    "repair": {"tests": [], "dropped": []}}))
    (c,) = compiled.concerns
    assert c.more_anchors == [P2] and c.more_quotes == ["summarized as the median across the three sites"]
    assert any("not found" in w for w in compiled.warnings)  # the unfound further quote is dropped, with a warning
    ctx = LinkContext.for_papers(store, [PID], [])
    (p,) = documented_problems(FactBook(compiled, None, [], check=lambda a: check_assertion(a, ctx)), [])
    assert p.evidence_ids == [P1, P2] and p.quote == TWO_PLACES["quote"]
    assert "more_quotes" not in p.model_dump()  # shown to the semantic check, never written to the dossier


def test_a_number_its_quotes_do_not_show_goes_to_the_firewall_unchecked_and_a_second_quote_clears_it(tmp_path):
    store = synthetic_store(tmp_path)
    ctx = LinkContext.for_papers(store, [PID], [])
    text = ("The methods summarize response as the median across the three sites, while the results give a standard "
            "error of ± 0.15 for the response rate.")
    on_p2 = {"kind": "reporting", "description": text, "anchor": P2,
             "quote": "summarized as the median across the three sites"}
    for concern, cited, unchecked in ((on_p2, [P2], True),
                                      ({**on_p2, "more": [{"quote": "The standard error of the response rate was ± 0.15.",
                                                           "anchor": P1}]}, [P2, P1], False)):
        compiled = compile_paper(store, PID, RoutedLLM({"compile*": compile_draft(PID, concerns=[concern]),
                                                        "repair": {"tests": [], "dropped": []}}))
        book = FactBook(compiled, None, [], check=lambda a: check_assertion(a, ctx))
        (p,) = documented_problems(book, [])
        assert p.evidence_ids == cited and (p.assertion_id in book.unchecked) is unchecked  # 0.15 is printed on p1 only
        assert p.assertion_id in book.model_written
        # with no model to repair it, the firewall strips the unchecked one and keeps the checked one
        out = run_firewall([Item(id=p.assertion_id, assertion=p)], ctx, None, [P1, P2], FirewallReport(), "t")
        assert (out[p.assertion_id] is None) is unchecked


def test_the_excerpt_shows_a_window_around_each_quote():
    text = "A" * 3000 + " first quoted sentence here. " + "B" * 3000 + " second quoted sentence here. " + "C" * 3000
    ctx = SimpleNamespace(receipts={}, store=SimpleNamespace(resolve=lambda eid: SimpleNamespace(content_excerpt=text)))
    one = evidence_excerpt("p", ctx, "first quoted sentence")
    both = evidence_excerpt("p", ctx, ["first quoted sentence", "second quoted sentence"])
    assert "first quoted" in one and "second quoted" not in one
    assert "first quoted" in both and "second quoted" in both and len(both) < 1000


def test_a_restated_problem_from_the_model_is_dropped_but_a_new_one_is_kept():
    def a(aid, text, ev="p4"):
        return Assertion(assertion_id=aid, text=text, evidence_ids=[ev], evidence_role="direct_measurement")
    items = [a("P1", "Performance comes from cross-validation within the same cohort, with no independent test set, so "
                     "sensitivity and specificity may be optimistic."),
             a("P2", "The healthy controls are younger than the patients, which could inflate discrimination."),
             a("P.L1", "The authors acknowledge that no independent test set was used, so cross-validated performance "
                       "may be optimistic."),
             a("P.L2", "The binomial P-values do not state the null proportion tested."),
             a("P.L3", "No independent test set was used, so cross-validated performance may be optimistic.", ev="p9")]
    assert [x.assertion_id for x in distinct(items)] == ["P1", "P2", "P.L2", "P.L3"]  # P.L3 cites other evidence
