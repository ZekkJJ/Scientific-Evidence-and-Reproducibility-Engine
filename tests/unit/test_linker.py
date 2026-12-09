"""Milestone 4 linker tests: deterministic per-assertion checks, the semantic/repair firewall, and the
collection-summary rules. Synthetic data and a fake LLM only."""

from __future__ import annotations

import json

import pytest

from reviewer.adjudication.collection import SharedSignal, deterministic_collection, shared_signals
from reviewer.adjudication.models import Assertion, CollectionSummary
from reviewer.adjudication.uncertainty import assess_paper
from reviewer.adjudication.verdicts import adjudicate
from reviewer.adjudication.corrections import resolve_errata
from reviewer.compiler.methodology import compile_paper
from reviewer.execution.run import execute_and_compare
from reviewer.linker.citations import LinkContext, check_assertion, ungrounded_numbers
from reviewer.linker.grounding import firewall_collection, firewall_dossier
from tests.m4_helpers import RoutedLLM, all_supported, compile_draft, page, synthetic_store
from tests.synthetic_store import P1, P2, PID, TRIAL_ANCHOR

OCR_TEXT = "The alele fre- quency of the marker was 0.50 t 0.06 in ca ses."


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("m4_linker")
    store = synthetic_store(tmp, extra={5: {"text": OCR_TEXT, "page_class": "ocr_layer"}})
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": compile_draft(PID), "repair": {"tests": [], "dropped": []}}))
    execution = execute_and_compare(compiled, store, tmp / "out")
    errata = resolve_errata(compiled, store, execution)
    return {"store": store, "compiled": compiled, "execution": execution, "errata": errata,
            "assessments": assess_paper(compiled, execution, errata), "ctx": LinkContext.for_papers(store, [PID], [execution])}


def A(text, ev, role="direct_measurement", quote=None) -> Assertion:
    return Assertion(assertion_id="x", text=text, evidence_ids=ev, evidence_role=role, quote=quote)


def run_id(run, test_id):
    return next(r.run_id for r in run["execution"].receipts if r.test_id == test_id)


def test_evidence_must_exist_and_belong_to_the_paper(run):
    ctx = run["ctx"]
    assert "does not exist" in check_assertion(A("x", [f"{PID}:paper.pdf:p99"]), ctx)[0]
    assert "does not exist" in check_assertion(A("x", ["R-made-up-run"], "computed_receipt"), ctx)[0]
    other = LinkContext(store=ctx.store, allowed_papers={"another_paper"}, receipts=ctx.receipts)
    assert "may not cite" in check_assertion(A("x", [P1]), other)[0]


def test_roles_need_matching_evidence(run):
    ctx = run["ctx"]
    assert "ExecutionReceipt" in check_assertion(A("Recomputed.", [P1], "computed_receipt"), ctx)[0]
    assert "source location" in check_assertion(A("Measured.", [run_id(run, "T001")], "direct_measurement"), ctx)[0]
    assert check_assertion(A("Recomputed.", [run_id(run, "T001")], "computed_receipt"), ctx) == []


def test_quotes_are_strict_on_clean_text_and_fuzzy_on_ocr(run):
    ctx = run["ctx"]
    assert check_assertion(A("ok", [P1], quote="The response rate in the treated arm was 50%"), ctx) == []
    assert "quote" in check_assertion(A("ok", [P1], quote="The response rate in the treated arm was 55%"), ctx)[0]
    assert "quote" in check_assertion(A("ok", [P1], quote="The respnse rate in the treated arm was 50%"), ctx)[0]  # typo: strict
    ocr = f"{PID}:paper.pdf:p5"
    assert check_assertion(A("ok", [ocr], quote="The allele frequency of the marker was 0.50 in cases"), ctx) == []


def test_numbers_must_be_grounded(run):
    ctx = run["ctx"]
    rid = run_id(run, "T001")
    assert check_assertion(A("T001 recomputed 0.5, i.e. 50% of treated patients.", [rid, P1], "computed_receipt"), ctx) == []
    assert "75" in check_assertion(A("The response rate was 75%.", [P1]), ctx)[0]
    assert "0.62" in check_assertion(A("T001 recomputed 0.62.", [rid], "computed_receipt"), ctx)[0]
    assert ungrounded_numbers("Claim 3 in Figure 2, published 2019, cites T001 and R-x-T001-abc.", []) == []
    assert ungrounded_numbers("4.6 x 10-5", [4.6e-5]) == [] and ungrounded_numbers("4.7 x 10-5", [4.6e-5]) == ["4.7e-05"]


def test_receipts_with_broken_input_anchors_fail(run):
    rid = run_id(run, "T001")
    broken = run["ctx"].receipts[rid].model_copy(update={"input_anchors": [f"{PID}:data/missing.xlsx:Trial"]})
    ctx = LinkContext(store=run["store"], allowed_papers={PID}, receipts={rid: broken})
    assert "do not resolve" in check_assertion(A("Recomputed.", [rid], "computed_receipt"), ctx)[0]


def _adjudicated(run, adj, semantic=all_supported, repair=None):
    llm = RoutedLLM({"adjudicate*": adj, "link:*:entailment*": semantic,
                     "link:*:repair*": repair or {"assertions": [], "dropped": []}})
    asm = adjudicate(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"], llm)
    d, report = firewall_dossier(asm.dossier, run["ctx"], llm, trusted=asm.trusted, fallback_summary=asm.fallback_summary,
                                 fallback_rationale=asm.fallback_rationale, fallback_justification=asm.fallback_justification)
    return d, report, llm


def test_one_semantic_call_strips_correct_quote_wrong_conclusion(run):
    adj = {"verdicts": [{"claim_id": 1, "verdict": "Verified", "assertions": [
        {"text": "The treatment cured every treated patient.", "evidence_ids": [P1], "evidence_role": "direct_measurement",
         "quote": "The response rate in the treated arm was 50%"}]}]}

    def semantic(system, user):
        return {"results": [{"id": i["id"], "supported": "cured" not in i["text"], "reason": "overstates the evidence"}
                            for i in json.loads(user)["items"]]}

    d, report, llm = _adjudicated(run, adj, semantic)
    assert [p for p in llm.purposes() if "entailment" in p] == [f"link:{PID}:entailment"]  # exactly one batched call
    assert "A1.L1" in report.stripped and all("cured" not in a.text for a in d.evidence_check[0].assertions)
    assert d.evidence_check[0].verdict == "Verified"  # the deterministic receipt facts still back the verdict


def test_repair_needs_a_verbatim_quote_from_offered_candidates(run):
    adj = {"verdicts": [{"claim_id": 1, "verdict": "Verified", "assertions": [
        {"text": "The response rate was 75% at the best site.", "evidence_ids": [P1], "evidence_role": "direct_measurement"},
        {"text": "Methods use a 90% site threshold.", "evidence_ids": [P2], "evidence_role": "method_definition"}]}]}
    repair = {"assertions": [
        {"id": "A1.L1", "text": "The treated-arm response rate was 50% (median of sites).", "evidence_ids": [P1],
         "evidence_role": "direct_measurement", "quote": "The response rate in the treated arm was 50%"},
        {"id": "A1.L2", "text": "Methods define a site median.", "evidence_ids": [P2], "evidence_role": "method_definition"}]}  # no quote
    d, report, _ = _adjudicated(run, adj, repair=repair)
    texts = [a.text for a in d.evidence_check[0].assertions]
    assert "The treated-arm response rate was 50% (median of sites)." in texts and report.repaired == ["A1.L1"]
    assert "A1.L2" in report.stripped


def test_a_repair_meets_the_same_support_check_and_is_stripped_when_unsupported(run):
    # a repaired assertion was only checked deterministically: a verbatim quote and grounded numbers can still sit under
    # a statement the evidence does not support, so the repair goes through the support check too
    adj = {"verdicts": [{"claim_id": 1, "verdict": "Verified", "assertions": [
        {"text": "The response rate was 75% at the best site.", "evidence_ids": [P1], "evidence_role": "direct_measurement"}]}]}
    repair = {"assertions": [
        {"id": "A1.L1", "text": "The treated-arm response rate of 50% proves the drug works.", "evidence_ids": [P1],
         "evidence_role": "direct_measurement", "quote": "The response rate in the treated arm was 50%"}]}

    def semantic(system, user):
        return {"results": [{"id": i["id"], "supported": "proves" not in i["text"] and "75%" not in i["text"],
                             "reason": "overstates the evidence"} for i in json.loads(user)["items"]]}

    d, report, llm = _adjudicated(run, adj, semantic, repair=repair)
    assert f"link:{PID}:recheck:entailment" in llm.purposes()
    assert "A1.L1" in report.stripped and "A1.L1" not in report.repaired and "A1.L1:repair" in report.semantic_failures
    assert all("proves" not in a.text for a in d.evidence_check[0].assertions)


def test_claim_without_surviving_evidence_is_downgraded(run):
    adj = {"verdicts": [{"claim_id": 2, "verdict": "Verified"}]}
    asm = adjudicate(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"], RoutedLLM({"adjudicate*": adj}))
    d = asm.dossier
    # remove the receipt the facts rely on: every assertion for claim 2 now cites a non-existent run
    ctx = LinkContext(store=run["store"], allowed_papers={PID}, receipts={k: v for k, v in run["ctx"].receipts.items() if "T002" not in k},
                      comparisons=run["ctx"].comparisons)
    d2, report = firewall_dossier(d, ctx, None, trusted=asm.trusted, fallback_summary=asm.fallback_summary,
                                  fallback_rationale=asm.fallback_rationale, fallback_justification=asm.fallback_justification)
    v2 = next(v for v in d2.evidence_check if v.claim_id == 2)
    assert v2.verdict == "Cannot be assessed" and 2 in report.downgraded and v2.assertions == []


def test_bad_summary_and_claim_statement_are_replaced(run):
    adj = {"summary": "The paper shows a 99% response rate.", "verdicts": []}

    def semantic(system, user):
        return {"results": [{"id": i["id"], "supported": i["id"] != "claim:1", "reason": "statement differs"}
                            for i in json.loads(user)["items"]]}

    d, report, _ = _adjudicated(run, adj, semantic)
    assert "99%" not in d.summary and "summary" in report.replaced
    assert d.main_claims[0].statement == run["compiled"].claims[0].quote and "claim:1" in report.replaced


def test_semantic_failure_keeps_deterministic_results(run):
    d, report, _ = _adjudicated(run, {"verdicts": []}, semantic=RuntimeError("provider down"))
    assert report.semantic_status == "failed" and d.data_and_code_check.verified


# ---------------------------------------------------------------- collection


def test_shared_topic_is_not_shared_data(run):
    store = run["store"]
    cs = CollectionSummary(paper_ids=[PID, "paper_b"], shared_data=[
        Assertion(assertion_id="S1", text="Both papers study treatment response.", evidence_ids=[P1, P2],
                  evidence_role="direct_measurement")])
    out, report = firewall_collection(cs, LinkContext.for_papers(store, [PID]), None, shared_signals=set())
    assert out.shared_data == [] and "S1" in report.stripped


def test_conflicts_need_two_papers_and_shared_data_needs_a_signal(run):
    store = run["store"]
    conflict = Assertion(assertion_id="C1", text="Response differs.", evidence_ids=[P1], evidence_role="direct_measurement")
    cs = CollectionSummary(paper_ids=[PID], conflicting_findings=[conflict])
    out, report = firewall_collection(cs, LinkContext.for_papers(store, [PID]), None, shared_signals=set())
    assert out.conflicting_findings == [] and "two papers" in report.stripped["C1"][0]


def test_signals_from_identical_files(tmp_path):
    from tests.synthetic_store import build_store
    from reviewer.evidence.store import EvidenceStore

    s1 = build_store(tmp_path / "a")
    idx = s1.indexes[PID]
    twin = idx.model_copy(deep=True, update={"paper_id": "twin_paper", "anchors": [
        a.model_copy(update={"anchor_id": a.anchor_id.replace(PID, "twin_paper", 1), "paper_id": "twin_paper"}) for a in idx.anchors]})
    store = EvidenceStore({PID: idx, "twin_paper": twin}, s1.cache)
    sigs = shared_signals(store, [PID, "twin_paper"])
    assert any(s.kind == "identical_file" and "data/trial.xlsx" in s.key for s in sigs)
    ctx = LinkContext.for_papers(store, [PID, "twin_paper"])
    from reviewer.adjudication.models import ClaimItem, ClaimVerdict, DataCodeCheck, PaperDossier, Recommendation, ReportingGaps

    def dossier(pid):
        return PaperDossier(paper_id=pid, summary="s", main_claims=[ClaimItem(claim_id=1, statement="x", evidence_ids=[f"{pid}:paper.pdf:p1"])],
                            evidence_check=[ClaimVerdict(claim_id=1, verdict="Cannot be assessed", verification_scope="unassessable", rationale="r")],
                            data_and_code_check=DataCodeCheck(), reporting_gaps=ReportingGaps(),
                            recommendation=Recommendation(decision="Major revision", confidence="Low", justification="j"))
    res = deterministic_collection([dossier(PID), dossier("twin_paper")], sigs, ctx)
    assert res.summary.shared_data and all(len({e.split(":")[0] for e in a.evidence_ids}) == 2 for a in res.summary.shared_data)
    out, report = firewall_collection(res.summary, ctx, None, shared_signals={s.pair for s in sigs})
    assert out.shared_data == res.summary.shared_data
    assert SharedSignal("x", "k", (PID, "twin_paper"), (P1, P1)).pair == frozenset({PID, "twin_paper"})
