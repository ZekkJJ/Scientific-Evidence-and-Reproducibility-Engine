"""Guards from the review of repairable concerns: a repair is kept only when its re-check confirms it, Accept cannot
stand beside a documented problem that survived the firewall, a malformed optional field cannot cost a compile draft,
the restatement filter keeps distinct problems, and an excerpt shows each quote whole."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from reviewer.adjudication.models import Assertion
from reviewer.adjudication.uncertainty import assess_paper
from reviewer.adjudication.verdicts import deterministic_dossier
from reviewer.adjudication.corrections import resolve_errata
from reviewer.compiler.claims import CompilerDraft
from reviewer.compiler.methodology import compile_paper
from reviewer.execution.run import execute_and_compare
from reviewer.linker.citations import LinkContext, evidence_excerpt
from reviewer.linker.grounding import FirewallReport, Item, distinct, firewall_dossier, run_firewall
from tests.m4_helpers import RoutedLLM, compile_draft, synthetic_store
from tests.synthetic_store import P1, P2, PID

OVERSTATED = Assertion(assertion_id="P.L1", text="The response rate in the treated arm was 50%, which proves the drug works.",
                       evidence_ids=[P1], evidence_role="direct_measurement")
REPAIRED = {"assertions": [{"id": "P.L1", "text": "The response rate in the treated arm was 50%.", "evidence_ids": [P1],
                            "evidence_role": "direct_measurement", "quote": "The response rate in the treated arm was 50%"}]}


def unsupported_first(system, user):
    return {"results": [{"id": i["id"], "supported": "proves" not in i["text"], "reason": "overstates"}
                        for i in json.loads(user)["items"]]}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("guards")
    store = synthetic_store(tmp)
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": compile_draft(PID), "repair": {"tests": [], "dropped": []}}))
    execution = execute_and_compare(compiled, store, tmp / "out")
    errata = resolve_errata(compiled, store, execution)
    return {"store": store, "compiled": compiled, "execution": execution, "errata": errata,
            "assessments": assess_paper(compiled, execution, errata), "ctx": LinkContext.for_papers(store, [PID], [execution])}


@pytest.mark.parametrize("recheck", [RuntimeError("overloaded"), {"results": []}])
def test_a_repair_its_recheck_does_not_confirm_is_stripped(run, recheck):
    llm = RoutedLLM({"t:recheck:entailment": recheck, "t:entailment": unsupported_first, "t:repair": REPAIRED})
    report = FirewallReport()
    out = run_firewall([Item(id="P.L1", assertion=OVERSTATED)], run["ctx"], llm, [P1, P2], report, "t")
    assert out["P.L1"] is None and "P.L1" in report.stripped and report.repaired == []
    confirmed = RoutedLLM({"t:recheck:entailment": unsupported_first, "t:entailment": unsupported_first, "t:repair": REPAIRED})
    out = run_firewall([Item(id="P.L1", assertion=OVERSTATED)], run["ctx"], confirmed, [P1, P2], FirewallReport(), "t")
    assert out["P.L1"].text == "The response rate in the treated arm was 50%."


def test_accept_does_not_stand_beside_a_documented_problem_that_survived(run):
    asm = deterministic_dossier(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"])
    problem = Assertion(assertion_id="P9", text="The paper gives a pooled count of 6 of 10 responders.", evidence_ids=[P1],
                        evidence_role="direct_measurement", quote="In total 6 of 10 treated patients responded.")
    d = asm.dossier.model_copy(update={
        "recommendation": asm.dossier.recommendation.model_copy(update={"decision": "Accept"}),
        "reporting_gaps": asm.dossier.reporting_gaps.model_copy(update={"documented_problems": [problem]})})
    out, report = firewall_dossier(d, run["ctx"], None, trusted=asm.trusted, fallback_summary=asm.fallback_summary,
                                   fallback_rationale=asm.fallback_rationale, fallback_justification=asm.fallback_justification,
                                   quoted={"P9"})
    assert [p.assertion_id for p in out.reporting_gaps.documented_problems] == ["P9"]
    assert out.recommendation.decision == "Minor revision" and any("Accept" in n for n in report.notes)


def test_a_malformed_further_quote_does_not_cost_the_compile_draft():
    draft = CompilerDraft.model_validate({"concerns": [
        {"description": "a", "quote": "q", "more": None},
        {"description": "b", "quote": "q", "more": ["a bare quote"]},
        {"description": "c", "quote": "q", "more": [{"quote": "q2", "anchor": None}, 5, None]}]})
    assert [len(c.more) for c in draft.concerns] == [0, 1, 1]
    assert draft.concerns[1].more[0].quote == "a bare quote" and draft.concerns[2].more[0].anchor == ""


def test_the_restatement_filter_keeps_problems_that_only_share_topic_words():
    def a(aid, text, ev="p4"):
        return Assertion(assertion_id=aid, text=text, evidence_ids=[ev], evidence_role="direct_measurement")
    report = FirewallReport()
    items = [a("P1", "The response rate is summarized as the median of the three sites rather than the pooled proportion."),
             a("P2", "Table 2 reports 120 patients in the treated arm but the text reports 118."),
             a("P3", "The printed Z (2.44) is inconsistent with the printed frequencies and SEs, which give Z of roughly 5.4."),
             a("P.L1", "No confidence interval is given for the response rate at the three sites."),
             a("P.L2", "Table 2 reports a mean age of 54 in the control arm but the text reports 57."),
             a("P.L3", "The printed Z of 2.44 is inconsistent with the printed frequencies, which give a Z of about 5.4.",
               ev="R-run")]
    assert [x.assertion_id for x in distinct(items, report)] == ["P1", "P2", "P3", "P.L1", "P.L2"]
    assert report.notes == ["P.L3 left out: it restates P3"]  # same numbers and words, though it cites a receipt


def test_each_excerpt_window_shows_its_whole_quote():
    long_quote = "The pooled estimate across all " + "participating centres " * 12 + "was 0.15"
    text = "A" * 2000 + " short focus here. " + "B" * 2000 + " " + long_quote + " " + "C" * 2000
    ctx = SimpleNamespace(receipts={}, store=SimpleNamespace(resolve=lambda eid: SimpleNamespace(content_excerpt=text)))
    excerpt = evidence_excerpt("p", ctx, ["short focus here", long_quote, "short focus here."])
    assert "short focus here" in excerpt and "was 0.15" in excerpt


def test_documented_problems_go_to_the_semantic_check_as_critiques(run):
    asm = deterministic_dossier(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"])
    problem = Assertion(assertion_id="P9", text="The paper gives a pooled count of 6 of 10 responders.", evidence_ids=[P1],
                        evidence_role="direct_measurement", quote="In total 6 of 10 treated patients responded.")
    d = asm.dossier.model_copy(update={
        "reporting_gaps": asm.dossier.reporting_gaps.model_copy(update={"documented_problems": [problem]})})
    seen = {}

    def semantic(system, user):
        items = json.loads(user)["items"]
        seen.update({i["id"]: i.get("critique", False) for i in items})
        return {"results": [{"id": i["id"], "supported": True} for i in items]}

    llm = RoutedLLM({"link:*:entailment*": semantic, "link:*:repair*": {"assertions": [], "dropped": []}})
    firewall_dossier(d, run["ctx"], llm, trusted=asm.trusted, fallback_summary=asm.fallback_summary,
                     fallback_rationale=asm.fallback_rationale, fallback_justification=asm.fallback_justification,
                     quoted={"P9"})
    assert seen["P9"] is True and seen.get("summary") is False
