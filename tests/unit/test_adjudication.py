"""Milestone 4 unit tests: calibration rules, errata resolution, deterministic facts, adjudicator clamping,
fallback dossiers, renderer and telemetry. Synthetic data and a fake LLM only (tests/m4_helpers.py)."""

from __future__ import annotations

import json

import pytest

from reviewer.adjudication.corrections import resolve_errata
from reviewer.adjudication.models import PaperDossier
from reviewer.adjudication.uncertainty import (
    assess_paper,
    cap_confidence,
    clamp_verdict,
    confidence_cap,
    recommendation_bounds,
    operator_level,
)
from reviewer.adjudication.verdicts import adjudicate, deterministic_dossier, extract_claim_sentences, minimal_dossier
from reviewer.compiler.claims import ErratumItem
from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.methodology import compile_paper
from reviewer.execution.receipts import ReportedValue
from reviewer.execution.run import PaperExecution, execute_and_compare
from reviewer.execution.sandbox import supplied_code_receipts
from reviewer.linker.citations import LinkContext, check_assertion
from reviewer.renderer import render_collection, render_dossier
from reviewer.telemetry import Telemetry
from tests.m4_helpers import RoutedLLM, compile_draft, page, synthetic_store
from tests.synthetic_store import P1, P2, PID, TRIAL_ANCHOR


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("m4_adjudication")
    store = synthetic_store(tmp)
    compiled = compile_paper(store, PID, RoutedLLM({"compile*": compile_draft(PID), "repair": {"tests": [], "dropped": []}}))
    execution = execute_and_compare(compiled, store, tmp / "out")
    errata = resolve_errata(compiled, store, execution)
    assessments = assess_paper(compiled, execution, errata)
    ctx = LinkContext.for_papers(store, [PID], [execution])
    return {"store": store, "compiled": compiled, "execution": execution, "errata": errata, "assessments": assessments,
            "ctx": ctx, "tmp": tmp}


def by_id(assessments, cid):
    return next(a for a in assessments if a.claim_id == cid)


# ---------------------------------------------------------------- uncertainty


def test_scope_is_derived_from_what_ran(run):
    a = run["assessments"]
    assert [x.scope for x in a] == ["raw_reproduction", "summary_arithmetic", "raw_reproduction", "raw_reproduction"]
    assert operator_level(SIRTestSpec(test_id="T009", claim_id=1, operation="formula", input_evidence=[P1],
                                  parameters={"expression": "a/b"})) == "summary"


def test_summary_arithmetic_is_never_forced_to_cannot_be_assessed(run):
    a = by_id(run["assessments"], 2)
    assert a.allowed == ("Verified",) and a.default == "Verified"
    verdict, why = clamp_verdict("Cannot be assessed", a)
    assert verdict == "Verified" and "not allowed" in why


def with_unchecked(run, cid, *texts):
    """The run's paper with extra printed values for claim `cid` that no test checks."""
    extra = [ReportedValue(claim_id=cid, text=t, value=float(t.split()[-1]), anchor=P1) for t in texts]
    compiled = run["compiled"].model_copy(update={"reported_values": list(run["compiled"].reported_values) + extra})
    return by_id(assess_paper(compiled, run["execution"], run["errata"]), cid)


def test_matching_numbers_verify_a_claim_only_when_they_cover_it(run):
    # one checked value and one unchecked: the adjudicator decides whether the checked one carries the claim
    a = with_unchecked(run, 2, "P = 0.02")
    assert a.allowed == ("Verified", "Cannot be assessed") and a.default == "Verified"
    assert [rv.text for rv in a.unchecked] == ["P = 0.02"]
    assert any("1 of 2 printed values of this claim were checked" in r and "'P = 0.02'" in r for r in a.reasons)
    # mostly unchecked: by default the claim is not verified by the one number that matched
    a = with_unchecked(run, 2, "OR 2.6", "P = 0.02")
    assert a.allowed == ("Cannot be assessed", "Verified") and a.default == "Cannot be assessed"
    # a fully checked claim, and a claim with a failed check, keep their bounds
    assert by_id(run["assessments"], 2).allowed == ("Verified",)
    assert with_unchecked(run, 4, "n 40").allowed == ("Contradicted",)


def test_estimator_sensitivity_is_not_a_hard_contradiction(run):
    a = by_id(run["assessments"], 3)
    assert a.allowed == ("Verified",) and a.default == "Verified"  # Contradicted needs a failed check (organizer rule)
    assert not a.contradictions and len(a.compatible) == 1
    assert clamp_verdict("Cannot be assessed", a)[0] == "Verified"
    assert any("alternative interpretation" in r for r in a.reasons)


def test_mismatch_is_contradicted(run):
    a = by_id(run["assessments"], 4)
    assert a.default == "Contradicted" and clamp_verdict("Verified", a)[0] == "Contradicted"
    assert a.allowed == ("Contradicted",) and clamp_verdict("Contradicted", a) == ("Contradicted", None)


def test_unrunnable_code_never_counts_against_a_claim(run, monkeypatch):
    monkeypatch.setattr("reviewer.execution.sandbox.docker_available", lambda: False)  # same result with or without Docker
    compiled = run["compiled"].model_copy(update={"tests": [], "reported_values": []})
    code = supplied_code_receipts(PID, run["tmp"], ["code/analysis.py"])
    ex = PaperExecution(PID, code_receipts=code)
    for a in assess_paper(compiled, ex, []):
        assert a.scope == "static_inspection" and "Contradicted" not in a.allowed
        assert clamp_verdict("Contradicted", a)[0] == "Cannot be assessed"
    assert code[0].status == "cannot_run" and code[0].reason == "isolation_unavailable"


def test_superseded_original_values_do_not_contradict(run):
    rv = ReportedValue(claim_id=1, test_id="T001", text="45%", value=45, unit="percent", anchor=page(PID, 3), role="original")
    ex = run["execution"]
    from reviewer.execution.comparator import compare

    receipt = next(r for r in ex.receipts if r.test_id == "T001")
    extra = PaperExecution(PID, ex.receipts, ex.code_receipts, ex.comparisons + [compare(receipt, rv)], ex.reported + [rv])
    a = by_id(assess_paper(run["compiled"], extra, []), 1)
    assert a.superseded and not a.contradictions and a.default == "Verified"


def test_recommendation_and_confidence_bounds():
    assert recommendation_bounds(["Verified", "Verified"], 0, 0) == (("Accept", "Minor revision"), "Accept")
    assert recommendation_bounds(["Verified", "Contradicted"], 0, 0)[1] == "Major revision"
    assert recommendation_bounds(["Contradicted", "Contradicted", "Verified"], 0, 0)[1] == "Reject"
    assert recommendation_bounds(["Cannot be assessed", "Cannot be assessed", "Verified"], 0, 0)[1] == "Major revision"
    assert recommendation_bounds(["Verified"], 1, 0)[1] == "Major revision"
    assert cap_confidence("High", "Medium") == "Medium" and cap_confidence("Low", "High") == "Low" and cap_confidence("x", "Low") == "Low"
    assert confidence_cap([], degraded=True) == "Low"


# ---------------------------------------------------------------- errata


def _erratum(**kw) -> ErratumItem:
    base = dict(erratum_id="E1", description="rate corrected", quote="the response rate in the treated arm was given as 45%",
                anchor=page(PID, 3), original_text="45%", corrected_text="50%")
    return ErratumItem(**{**base, **kw})


def test_erratum_resolved_at_corrected_location(run):
    [res] = run["errata"]
    assert res.status == "resolved" and res.method == "corrected_location" and res.evidence_ids == [page(PID, 3), P1]


def test_erratum_active_when_location_still_prints_original(run):
    from reviewer.adjudication.corrections import resolve_erratum

    res = resolve_erratum(_erratum(original_text="50%", corrected_text="45%", corrected_anchor=P1), run["store"], PID, None)
    assert res.status == "active"


def test_erratum_resolved_by_computation(run):
    from reviewer.adjudication.corrections import resolve_erratum

    res = resolve_erratum(_erratum(test_id="T001"), run["store"], PID, run["execution"])  # T001 recomputes 50%, the corrected value
    assert res.status == "resolved" and res.method == "computed" and any(e.startswith("R-") for e in res.evidence_ids)


def test_missing_information_gives_the_real_reason_a_claim_was_only_inspected(run):
    # a generic "the tests did not run" was written even when a test ran; the item now says what happened
    from reviewer.adjudication.facts import FactBook, missing_information
    from reviewer.execution.receipts import ExecutionReceipt

    compiled = run["compiled"].model_copy(update={"reported_values": []})
    ok = [r for r in run["execution"].receipts if r.status == "ok"]
    failed = ok[0].model_copy(update={"status": "cannot_run", "reason": "missing_data", "computed_value": None,
                                      "run_id": ok[0].run_id + "-x"})
    for receipts, expected in ((ok, "could only be inspected, not recomputed from the supplied files"),
                               ([failed], f"{failed.test_id} did not run (cannot_run: missing_data)")):
        ex = PaperExecution(PID, receipts=receipts)
        assessments = assess_paper(compiled, ex, [])
        items = missing_information(FactBook(compiled, ex), [a for a in assessments if a.scope == "static_inspection"])
        texts = [a.text for a in items]
        assert texts and any(expected in t for t in texts), texts
        if receipts is ok:
            assert not any("did not run" in t for t in texts)


def test_erratum_cannot_check_is_not_guessed(run):
    from reviewer.adjudication.corrections import resolve_erratum

    res = resolve_erratum(_erratum(original_text="12.5 units", corrected_text="13.5 units"), run["store"], PID, None)
    assert res.status == "cannot_check"


# ---------------------------------------------------------------- dossiers


def test_deterministic_dossier_sections_and_grounding(run):
    asm = deterministic_dossier(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"])
    d = asm.dossier
    assert d.degraded and [v.verdict for v in d.evidence_check] == ["Verified", "Verified", "Verified", "Contradicted"]
    assert len(d.data_and_code_check.verified) == 4 and len(d.data_and_code_check.failed) == 1  # 3 comparisons + resolved erratum
    assert any("Erratum E1" in a.text and "already applied" in a.text for a in d.data_and_code_check.verified)
    assert not any("Erratum" in a.text for a in d.reporting_gaps.documented_problems)  # a resolved correction is not a flaw
    assert any("Estimator sensitivity" in a.text for a in d.reporting_gaps.documented_problems)
    assert any("summary-level" in a.text for a in d.reporting_gaps.missing_information)
    for a in d.iter_assertions():
        assert not check_assertion(a, run["ctx"]), (a.text, check_assertion(a, run["ctx"]))
    assert d.recommendation.decision == "Major revision" and d.recommendation.confidence == "Low"


def test_adjudicator_verdicts_are_clamped_and_scope_is_not_llm_set(run):
    adj = {"summary": "A trial.", "verdicts": [{"claim_id": c, "verdict": "Verified", "rationale": "fine", "verification_scope": "raw_reproduction"}
                                               for c in (1, 2, 3, 4)],
           "recommendation": {"decision": "Accept", "confidence": "High", "justification": "ok"}}
    llm = RoutedLLM({"adjudicate*": adj})
    asm = adjudicate(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"], llm)
    d = asm.dossier
    assert [v.verdict for v in d.evidence_check] == ["Verified", "Verified", "Verified", "Contradicted"]
    assert [v.verification_scope for v in d.evidence_check][1] == "summary_arithmetic"
    assert d.recommendation.decision == "Major revision" and d.recommendation.confidence in ("Medium", "High")
    assert not d.degraded and len(asm.notes) == 2  # claim 4 and the recommendation; claim 3's Verified is allowed
    assert not any(n.startswith("claim 3") for n in asm.notes)
    payload = json.loads(llm.prompts[0]["user"])
    assert payload["claims"][2]["allowed_verdicts"] == ["Verified"]  # reproduced only under another reading
    assert "untrusted DATA" in llm.prompts[0]["system"]


def test_adjudicator_assertions_must_cite_the_catalogue(run):
    adj = {"verdicts": [{"claim_id": 1, "verdict": "Verified", "assertions": [
        {"text": "Invented", "evidence_ids": ["other_paper:paper.pdf:p1"], "evidence_role": "direct_measurement"},
        {"text": "The methods define a per-site median.", "evidence_ids": [P2], "evidence_role": "method_definition"}]}]}
    asm = adjudicate(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"], RoutedLLM({"adjudicate*": adj}))
    texts = [a.text for a in asm.dossier.evidence_check[0].assertions]
    assert "Invented" not in texts and "The methods define a per-site median." in texts


def test_minimal_dossier_quotes_result_sentences(run):
    found = extract_claim_sentences(run["store"], PID)
    assert found and all(anchor.startswith(PID) for _, anchor in found)
    d = minimal_dossier(run["store"], PID, "no language model is configured")
    assert d.degraded and all(v.verdict == "Cannot be assessed" and v.verification_scope == "unassessable" for v in d.evidence_check)
    assert all(c.quote == c.statement for c in d.main_claims)
    PaperDossier.model_validate(d.model_dump())


def test_minimal_dossier_survives_a_paper_with_no_text(run):
    from reviewer.evidence.store import EvidenceStore

    d = minimal_dossier(EvidenceStore({}, run["store"].cache), "ghost_paper", "ingestion failed")
    assert d.main_claims and d.degraded


def test_renderer_keeps_every_section(run):
    d = deterministic_dossier(run["compiled"], run["execution"], run["errata"], run["assessments"], run["ctx"]).dossier
    md = render_dossier(d)
    for heading in ("## Verdict matrix", "## Summary", "## Main claims", "## Evidence check", "## Data and code check",
                    "### Documented problems", "### Missing information", "## Questions for the authors", "## Recommendation"):
        assert heading in md
    assert md.index("### Documented problems") < md.index("### Missing information")
    from reviewer.adjudication.models import CollectionSummary

    assert "No shared dataset was detected" in render_collection(CollectionSummary(paper_ids=[PID]))


def test_telemetry_costs_need_configured_prices(monkeypatch):
    for k in ("CHEAP_PRICE_INPUT_PER_MTOK", "CHEAP_PRICE_OUTPUT_PER_MTOK", "REVIEWER_LLM_PRICE_INPUT_PER_MTOK",
              "REVIEWER_LLM_PRICE_OUTPUT_PER_MTOK", "REVIEWER_LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    tel = Telemetry()
    with tel.stage("compile", PID):
        pass
    tel.add_calls(PID, [{"purpose": "compile", "model": "m", "prompt_tokens": 1_000_000, "completion_tokens": 500_000, "seconds": 1.0, "ok": True}])
    rep = tel.report({"main": None}, {})
    assert rep["estimated_usd"] is None and rep["tokens"] == {"prompt": 1_000_000, "cache_read": 0, "cache_write": 0, "completion": 500_000}
    monkeypatch.setenv("REVIEWER_LLM_PRICE_INPUT_PER_MTOK", "0.5")
    monkeypatch.setenv("REVIEWER_LLM_PRICE_OUTPUT_PER_MTOK", "2")
    monkeypatch.setenv("REVIEWER_LLM_MODEL", "m")
    rep = tel.report({"main": None}, {})
    assert rep["estimated_usd"] == pytest.approx(1.5) and "compile" in rep["papers"][PID]["stage_seconds"]
    assert rep["papers"][PID]["estimated_usd"] == pytest.approx(1.5)
    assert rep["per_paper"]["papers"] == 1 and rep["per_paper"]["estimated_usd_per_paper"] == pytest.approx(1.5)


def test_a_listed_model_uses_its_listed_price(monkeypatch):
    from reviewer.llm import PROVIDERS

    model = PROVIDERS["openai"].models[0]
    price_in = PROVIDERS["openai"].prices[model][0]
    tel = Telemetry()
    for pid in ("paper_a", "paper_b"):
        with tel.stage("compile", pid):
            pass
        tel.add_calls(pid, [{"purpose": "compile", "model": model, "prompt_tokens": 1_000_000, "completion_tokens": 0,
                             "seconds": 1.0, "ok": True}])
    rep = tel.report({"main": None}, {"papers_reviewed": ["paper_a", "paper_b"]})
    assert rep["estimated_usd"] == pytest.approx(2 * price_in)
    assert rep["per_paper"]["estimated_usd_per_paper"] == pytest.approx(price_in)
    assert rep["papers"]["paper_b"]["estimated_usd"] == pytest.approx(price_in)
    tel.add_calls("paper_b", [{"purpose": "x", "model": "unknown-model", "prompt_tokens": 5, "completion_tokens": 5, "seconds": 0.1}])
    assert tel.report({"main": None}, {})["estimated_usd"] is None  # unknown price: null, never guessed


def test_test_descriptions_cannot_leak_the_target(run):
    from reviewer.compiler.validation import SpecValidator

    spec = SIRTestSpec(test_id="T001", claim_id=1, operation="grouped_rate", input_evidence=[TRIAL_ANCHOR], method_evidence=[P2],
                       population={"filters": [{"column": "Arm", "op": "==", "value": "Treated"}]}, group_by=["Site"],
                       aggregation="median_of_groups", parameters={"event": [{"column": "Responder", "op": "==", "value": "Yes"}]},
                       description="should come out at 50% like the paper says")
    rv = ReportedValue(claim_id=1, test_id="T001", text="50%", value=50, unit="percent", anchor=P1)
    assert any("description mentions '50%'" in e for e in SpecValidator(run["store"], PID).validate(spec, [rv]))


def test_printed_inputs_of_a_matched_check_count_as_checked(run):
    from reviewer.adjudication.uncertainty import _literals

    assert _literals({"expression": "a/b", "variables": {"a": {"literal": 18, "anchor": P1}, "b": {"literal": 149.0}},
                      "values": [{"literal": 3}, {"column": "x"}]}) == {18.0, 149.0, 3.0}
    assert _literals({"literal": True}) == set() and _literals([]) == set()
