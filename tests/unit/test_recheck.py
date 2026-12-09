"""Blind re-check of failed tests: the three outcomes, blindness to the printed target, rejected revisions,
checkpoint reuse, and how withdrawn comparisons reach the verdict bounds and the dossier facts.

Synthetic truths (tests/synthetic_store.py): control arm 2 of 6 responders (0.333), 2 of 5 without patient P15;
treated arm pooled 6/10 = 0.6, median of sites 0.5.
- T005 (claim 4): pooled control rate 0.333 vs printed "40%" -> mismatch.
- T006 (claim 1, added here): pooled treated rate 0.6 vs printed "50%" -> mismatch; T001 (median) matches "50%".
"""

from __future__ import annotations

import copy
import re

import pytest

from reviewer.adjudication.corrections import resolve_errata
from reviewer.adjudication.facts import FactBook, claim_facts, data_and_code_items, missing_information
from reviewer.adjudication.uncertainty import assess_paper
from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.methodology import compile_paper
from reviewer.compiler.recheck import failed_tests, recheck_failed, revised_id
from reviewer.compiler.validation import SpecValidator
from reviewer.execution.receipts import ReportedValue
from reviewer.execution.run import execute_and_compare
from reviewer.linker.citations import LinkContext, check_assertion
from reviewer.textnorm import blind_targets, mask_numbers
from tests.m4_helpers import CONTROL, EVENT, TREATED, RoutedLLM, compile_draft, page, synthetic_store, trial
from tests.synthetic_store import P1, PID


def draft_with_failures() -> dict:
    d = copy.deepcopy(compile_draft(PID))
    t005 = next(t for t in d["tests"] if t["test_id"] == "T005")
    t005["method_evidence"] = [page(PID, 2), page(PID, 4)]  # the page printing "40%" is shown to the re-check, masked
    d["claims"][0]["reported_values"].append(
        {"text": "50%", "value": 50, "unit": "percent", "relation": "=", "anchor": P1, "test_id": "T006"})
    d["tests"].append({"test_id": "T006", "claim_id": 1, "operation": "grouped_rate", "input_evidence": [trial(PID)],
                       "method_evidence": [page(PID, 2)], "population": TREATED, "aggregation": "pooled", "parameters": EVENT,
                       "description": "pooled responder rate over all treated patients"})
    return d


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("recheck")
    store = synthetic_store(tmp)
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": draft_with_failures(), "repair": {"tests": [], "dropped": []}}))
    assert {t.test_id for t in compiled.tests} >= {"T005", "T006"}
    return {"store": store, "compiled": compiled, "tmp": tmp}


def run(base, decisions, work=None):
    """Fresh execution, one re-check with the given decisions, then the calibrated assessments."""
    store, compiled = base["store"], base["compiled"]
    execution = execute_and_compare(compiled, store)
    llm = RoutedLLM({"recheck": decisions if not isinstance(decisions, dict) or "rechecks" in decisions else {"rechecks": []}})
    notes = recheck_failed(compiled, execution, store, llm, work)
    errata = resolve_errata(compiled, store, execution)
    assessments = {a.claim_id: a for a in assess_paper(compiled, execution, errata)}
    ctx = LinkContext.for_papers(store, [PID], [execution])
    book = FactBook(compiled, execution, errata, check=lambda a: check_assertion(a, ctx))
    return {"execution": execution, "llm": llm, "notes": notes, "a": assessments, "book": book}


def decide(*items):
    return {"rechecks": [dict(i) for i in items]}


CONTROL_WITHOUT_P15 = {"population": {"filters": CONTROL["filters"] + [{"column": "Patient", "op": "!=", "value": "P15"}]},
                       "description": "pooled responder rate in the control arm, excluding the patient without marker data"}


# ---------------------------------------------------------------- selection and blindness


def test_only_failed_primary_tests_are_rechecked(base):
    execution = execute_and_compare(base["compiled"], base["store"])
    picked = {ft.spec.test_id: [rv.text for rv in ft.targets] for ft in failed_tests(base["compiled"], execution)}
    assert picked == {"T005": ["40%"], "T006": ["50%"]}  # T003 is reproduced by its alternative: not a failure


def test_recheck_call_never_sees_the_printed_target(base):
    out = run(base, decide({"test_id": "T005", "outcome": "method_correct"}, {"test_id": "T006", "outcome": "method_correct"}))
    [call] = [p for p in out["llm"].prompts if p["purpose"] == "recheck"]
    user = call["user"]
    assert "[masked]" in user  # "40%" on page 4 and "50%" on page 1 were shown, masked
    assert not re.search(r"(?<![\d.])(40|50)(\.0+)?(?![\d])", user)
    assert not re.search(r"(?<![\d.])0\.(4|5)0*(?![\d])", user)
    for leak in ("reported", "match_status", "mismatch", "recomputed_value", "40%", "50%"):
        assert leak not in user
    # what it does get: the original SIR, the method excerpt, the table schema and the blind receipt
    assert '"original_test"' in user and "pooled responder rate, control arm" in user
    assert "Methods. Response rates were computed per site" in user
    assert f"TABLE {trial(PID)}" in user and "data rows" in user
    assert '"computed_value": 0.333' in user and '"k": 2' in user and '"n": 6' in user


def test_mask_numbers_hides_every_printed_form_of_a_target():
    forms = blind_targets("2.60%", 2.6, "percent")
    text = "NRI % 2.60 (P=0.22); at most 2.6%; exactly 2.597; as a fraction 0.026; cells 2 (0.9) and 252"
    masked = mask_numbers(text, forms)
    assert "2.60" not in masked and "2.6%" not in masked and "2.597" not in masked and "0.026" not in masked
    assert "0.22" in masked and "2 (0.9)" in masked and "252" in masked
    assert mask_numbers("rate 100% of 1 sample", blind_targets("100%", 100, "percent")) == "rate [masked]% of 1 sample"


# ---------------------------------------------------------------- the three outcomes


def test_method_correct_keeps_contradicted(base):
    out = run(base, decide({"test_id": "T005", "outcome": "method_correct", "reason": "pooled control rate, as described"},
                           {"test_id": "T006", "outcome": "method_correct"}))
    a4 = out["a"][4]
    assert a4.allowed == ("Contradicted",) and a4.default == "Contradicted" and not a4.withdrawn
    assert any("confirmed" in r for r in a4.reasons)
    facts = claim_facts(out["book"], a4)
    assert any("follows the paper's described method" in f.text for f in facts)
    assert [r.outcome for r in out["execution"].rechecks] == ["method_correct", "method_correct"]


def test_revise_sir_runs_one_corrected_blind_test_and_shows_both_receipts(base):
    out = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "defect": "the patient without marker data was kept",
                            "reason": "r", "revised_test": CONTROL_WITHOUT_P15},
                           {"test_id": "T006", "outcome": "method_correct"}))
    ex = out["execution"]
    r = ex.recheck("T005")
    assert r.outcome == "revise_sir" and r.replaced and r.revised_test_id == revised_id("T005") == "T9005"
    assert [t.test_id for t in ex.revised_tests] == ["T9005"]
    revised = [c for rv, c in ex.pairs() if c.test_id == "T9005"]
    assert len(revised) == 1 and revised[0].match_status == "exact_match" and revised[0].recomputed_value == pytest.approx(0.4)
    a4 = out["a"][4]
    assert a4.default == "Verified" and len(a4.withdrawn) == 1 and not a4.unreplaced and not a4.contradictions
    facts = claim_facts(out["book"], a4)
    withdrawn = next(f for f in facts if "withdrawn" in f.text)
    assert r.original_run_id in withdrawn.evidence_ids and r.revised_run_id in withdrawn.evidence_ids
    assert any("T9005" in f.text and "matches the printed '40%'" in f.text for f in facts)
    dc = data_and_code_items(out["book"])
    assert any("withdrawn" in x.text for x in dc["could_not_be_run"]) and any("T9005" in x.text for x in dc["verified"])
    assert not any("T005 " in x.text or x.text.startswith("T005") for x in dc["failed"])


def test_a_corrected_test_that_still_fails_leaves_the_value_unchecked(base):
    # a second reading that no re-check confirmed is not evidence of an error in the paper: here the original
    # test lands below the printed 40% (0.33) and the corrected one above it (1.0), so the readings disagree
    out = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "defect": "d", "revised_test": {
        "population": {"filters": CONTROL["filters"] + [{"column": "Site", "op": "==", "value": "S1"}]},
        "description": "pooled responder rate at one site, control arm"}}))
    a4 = out["a"][4]
    assert not a4.contradictions and [c.test_id for _, c in a4.unconfirmed] == ["T9005"] and len(a4.withdrawn) == 1
    assert a4.default == "Cannot be assessed" and "Contradicted" not in a4.allowed
    facts = claim_facts(out["book"], a4)
    assert any("T9005" in f.text and "not itself confirmed" in f.text for f in facts)
    missing = missing_information(out["book"], list(out["a"].values()))
    assert any("Claim 4" in m.text and "unchecked" in m.text for m in missing)


def test_two_raw_data_readings_on_one_side_still_leave_the_value_unchecked(base):
    # original 0.33 and corrected 0.0 both fall below the printed 40%, but both read raw rows: an unseen
    # preprocessing step could explain both, so the value stays unchecked
    out = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "defect": "d", "revised_test": {
        "population": {"filters": CONTROL["filters"] + [{"column": "Site", "op": "==", "value": "S2"}]},
        "description": "pooled responder rate at one site, control arm"}}))
    a4 = out["a"][4]
    assert not a4.failed_twice and [c.test_id for _, c in a4.unconfirmed] == ["T9005"]
    assert "Contradicted" not in a4.allowed


def test_two_summary_readings_on_one_side_are_detected_for_the_reasons():
    # Strittmatter-type: a z statistic from printed estimates and SEs, 4.85 then 3.43 after the re-check, printed 2.44.
    # The agreement is reported in the reasons; it no longer counts against the claim (seen live: two misreadings of
    # one reclassification table, 3.38% and 5.55% against a correct printed 2.60%)
    from reviewer.adjudication.uncertainty import _failed_twice_on_one_side
    from reviewer.compiler.ir import SIRTestSpec
    from reviewer.execution.receipts import ComparisonResult, RecheckResult

    rv = ReportedValue(claim_id=3, text="2.44", value=2.44, relation="=", anchor=P1)
    def cmp(tid, value):
        return ComparisonResult(test_id=tid, claim_id=3, receipt_run_id=f"R-{tid}", reported_value=2.44,
                                reported_anchor=P1, recomputed_value=value, match_status="mismatch", delta=value - 2.44)
    def spec(tid, op):
        return SIRTestSpec(test_id=tid, claim_id=3, operation=op, input_evidence=[P1], parameters={})
    r = RecheckResult(test_id="T005", claim_id=3, outcome="revise_sir", original_run_id="R-T005", revised_test_id="T9005")
    pairs = [(rv, cmp("T005", 4.85)), (rv, cmp("T9005", 3.43))]
    summary = {"T005": spec("T005", "formula"), "T9005": spec("T9005", "formula")}
    assert _failed_twice_on_one_side(rv, pairs[1][1], pairs, [r], summary)
    below = [(rv, cmp("T005", 4.85)), (rv, cmp("T9005", 1.2))]
    assert not _failed_twice_on_one_side(rv, below[1][1], below, [r], summary)  # opposite sides: readings disagree
    raw = {"T005": spec("T005", "grouped_rate"), "T9005": spec("T9005", "grouped_rate")}
    assert not _failed_twice_on_one_side(rv, pairs[1][1], pairs, [r], raw)


def test_a_record_count_that_misses_the_printed_total_is_a_coverage_gap_not_a_contradiction(tmp_path):
    # "6 of 10 treated patients responded": counting the treated rows gives 10, not the printed 6. A count of the rows
    # shows which records the file holds (here, every patient rather than the responders), not that the paper is wrong.
    d = copy.deepcopy(compile_draft(PID))
    d["claims"][0]["reported_values"].append(
        {"text": "6", "value": 6, "unit": "count", "relation": "=", "anchor": P1, "test_id": "T007"})
    d["tests"].append({"test_id": "T007", "claim_id": 1, "operation": "cohort_count", "input_evidence": [trial(PID)],
                       "method_evidence": [page(PID, 2)], "population": TREATED, "aggregation": "", "parameters": {},
                       "description": "treated patients in the trial sheet"})
    store = synthetic_store(tmp_path)
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": d, "repair": {"tests": [], "dropped": []}}))
    out = run({"store": store, "compiled": compiled},
              decide({"test_id": "T005", "outcome": "method_correct"}, {"test_id": "T007", "outcome": "method_correct"}))
    a1 = out["a"][1]
    assert [c.test_id for _, c in a1.coverage] == ["T007"] and not a1.contradictions
    assert a1.allowed == ("Cannot be assessed", "Verified") and a1.default == "Cannot be assessed"  # T001 still matches
    assert out["a"][4].default == "Contradicted"  # a failed rate is still a contradiction
    facts = claim_facts(out["book"], a1)
    assert any("T007" in f.text and "does not count against the claim" in f.text for f in facts)
    missing = missing_information(out["book"], list(out["a"].values()))
    assert any("Claim 1" in m.text and "T007 counted 10 records" in m.text for m in missing)


def test_schema_insufficient_downgrades_to_cannot_be_assessed(base):
    out = run(base, decide({"test_id": "T005", "outcome": "schema_insufficient", "defect": "the arm assignment table is incomplete"},
                           {"test_id": "T006", "outcome": "schema_insufficient", "defect": "per-site counts are not supplied"}))
    a4, a1 = out["a"][4], out["a"][1]
    assert a4.scope == "static_inspection" and a4.allowed == ("Cannot be assessed",)
    # claim 1: T001 still matches, but part of the claim is now unchecked
    assert a1.allowed == ("Cannot be assessed", "Verified") and a1.default == "Cannot be assessed"
    assert len(a1.matches) == 1 and len(a1.unreplaced) == 1
    missing = missing_information(out["book"], list(out["a"].values()))
    assert any("could not be recomputed faithfully" in m.text and "Claim 1" in m.text for m in missing)


# ---------------------------------------------------------------- guards on the corrected test


def test_rejected_revisions_withdraw_the_original_and_record_why(base):
    leak = {"operation": "formula", "input_evidence": [P1], "method_evidence": [P1], "population": {}, "aggregation": "",
            "parameters": {"expression": "a * b / b", "variables": {"a": {"literal": 50, "anchor": P1},
                                                                     "b": {"literal": 10, "anchor": P1}}}}
    out = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "defect": "d", "revised_test": {
                               "operation": "lookup_value", "input_evidence": [P1], "population": {}, "aggregation": "",
                               "parameters": {"value": {"literal": 6, "anchor": P1}}}},
                           {"test_id": "T006", "outcome": "revise_sir", "defect": "d", "revised_test": leak}))
    ex = out["execution"]
    assert any("recompute" in e for e in ex.recheck("T005").revision_errors)
    assert any("target leakage" in e for e in ex.recheck("T006").revision_errors)
    assert not ex.revised_tests and all(r.withdrawn and not r.replaced for r in ex.rechecks)
    assert out["a"][4].default == "Cannot be assessed" and out["a"][1].default == "Cannot be assessed"
    facts = claim_facts(out["book"], out["a"][4])
    assert any("was not used" in f.text or "withdrawn" in f.text for f in facts)


def test_an_unchanged_revision_counts_as_method_correct(base):
    out = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "revised_test": {"description": "same computation, reworded"}}))
    assert out["execution"].recheck("T005").outcome == "method_correct" and out["a"][4].default == "Contradicted"


def test_a_named_defect_without_a_real_correction_withdraws_the_comparison(base):
    # live: the re-check named the defect (a group count used as its own denominator) but resubmitted the same test;
    # counting that as method_correct confirmed a contradiction the re-check itself had explained away
    out = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "defect": "the denominator is the wrong group",
                            "revised_test": {"description": "same computation, reworded"}}))
    r = out["execution"].recheck("T005")
    assert r.outcome == "schema_insufficient" and r.withdrawn and "left unchecked" in r.reason
    assert out["a"][4].default == "Cannot be assessed"


def test_missing_or_unknown_decisions_leave_the_comparison_standing(base):
    out = run(base, decide({"test_id": "T005", "outcome": "probably fine"}))
    assert not out["execution"].rechecks and out["a"][4].default == "Contradicted"
    assert any("no usable decision for T005" in n for n in out["notes"])


def test_decision_is_checkpointed_and_reused_on_resume(base, tmp_path):
    first = run(base, decide({"test_id": "T005", "outcome": "revise_sir", "defect": "d", "revised_test": CONTROL_WITHOUT_P15}),
                work=tmp_path)
    assert (tmp_path / "recheck.json").exists() and (tmp_path / "execution" / f"{PID}.json").exists()
    again = run(base, [RuntimeError("must not be called")], work=tmp_path)
    assert again["llm"].purposes() == []
    assert again["execution"].recheck("T005").replaced and again["a"][4].default == "Verified"
    assert first["execution"].recheck("T005").revised_run_id == again["execution"].recheck("T005").revised_run_id


def test_no_failed_test_means_no_recheck_call(base, tmp_path):
    store = base["store"]
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": compile_draft(PID, with_conflicts=False),
                                                    "repair": {"tests": [], "dropped": []}}))
    execution = execute_and_compare(compiled, store)
    llm = RoutedLLM({"recheck": RuntimeError("must not be called")})
    assert recheck_failed(compiled, execution, store, llm, tmp_path) == [] and llm.purposes() == []


def test_validator_rejects_a_formula_that_ignores_a_declared_input(base):
    spec = SIRTestSpec(test_id="T020", claim_id=2, operation="formula", input_evidence=[P1], method_evidence=[P1],
                       parameters={"expression": "a / b", "variables": {"a": {"literal": 6, "anchor": P1},
                                                                        "b": {"literal": 10, "anchor": P1},
                                                                        "c": {"literal": 0.15, "anchor": P1}}})
    errors = SpecValidator(base["store"], PID).validate(spec)
    assert any("declared but never used" in e and "'c'" in e for e in errors)


def test_null_fields_in_the_reply_are_accepted(base):
    out = run(base, decide({"test_id": "T005", "outcome": "schema_insufficient", "defect": None, "reason": None,
                            "revised_test": "none"}))
    r = out["execution"].recheck("T005")
    assert r.outcome == "schema_insufficient" and r.defect == "" and out["a"][4].default == "Cannot be assessed"


def test_a_method_correct_decision_whose_reason_names_a_defect_does_not_confirm_the_test():
    # seen live: "the test averages all four focal-shift values, which is a different quantity from the single 1.49-NA
    # value the paper prints ... the test does not restrict to the NA 1.49 row", returned as method_correct
    from reviewer.compiler.recheck import names_a_defect
    assert names_a_defect("The test averages all four rows, which is a different quantity from the single value printed.")
    assert names_a_defect("The test does not restrict to the NA 1.49 row the table specifies.")
    assert names_a_defect("It uses the wrong denominator for the rate.")
    # ordinary confirmations, including ones that mention what the paper does not do, are left alone
    assert not names_a_defect("The test computes the pooled rate over all treated rows, as the methods describe.")
    assert not names_a_defect("The paper does not restrict the population, so the test uses every row.")
    assert not names_a_defect("The denominator choice (total nucleotides sequenced) is the only one the paper supplies.")
