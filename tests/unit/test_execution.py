"""Milestone 3 unit tests: tables, operators, executor isolation, sandbox gate, comparator, validator, text grounding.

All data is synthetic (tests/synthetic_store.py); no starter papers, no network, no worker processes.
"""

from __future__ import annotations

import math
import time

import pytest

from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.validation import SpecValidator, validate_reported
from reviewer.execution import executor as executor_mod
from reviewer.execution import sandbox
from reviewer.execution.comparator import compare, compare_scalar
from reviewer.execution.executor import execute_paper, execute_spec
from reviewer.execution.operators import OPERATORS, OperatorDef, OpResult, LookupParams, safe_eval
from reviewer.execution.receipts import ExecutionReceipt, ReportedColumn, ReportedValue
from reviewer.execution.tables import TableError, load_table
from reviewer.textnorm import contains, half_unit, normalize, number_printed_in, printed_numbers
from tests.synthetic_store import BLOCKS_ANCHOR, CSV_ANCHOR, P1, P2, PID, TRIAL_ANCHOR, build_store


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return build_store(tmp_path_factory.mktemp("synthetic_store"))


def spec(test_id="T001", **kw) -> SIRTestSpec:
    kw.setdefault("claim_id", 1)
    kw.setdefault("method_evidence", [P2])
    return SIRTestSpec(test_id=test_id, **kw)


def rv(text, value, unit="raw", **kw) -> ReportedValue:
    return ReportedValue(claim_id=kw.pop("claim_id", 1), text=text, value=value, unit=unit, anchor=kw.pop("anchor", P1), **kw)


TREATED = {"filters": [{"column": "Arm", "op": "==", "value": "Treated"}]}
RESPONDER = {"event": [{"column": "Responder", "op": "==", "value": "yes"}]}  # case-insensitive match


# ---------------------------------------------------------------- tables


def test_table_layout_and_column_references(store):
    t = load_table(store, TRIAL_ANCHOR)
    assert t.row_numbers[0] == 4 and t.row_numbers[-1] == 19
    assert t.resolve("Marker").letter == "E" and t.resolve("col:E").header == "Marker" and t.resolve("  marker ").letter == "E"
    assert t.legend == {"*": "below_detection_limit"} and t.legend_cells == {"*": "Trial!A21"}
    b = load_table(store, BLOCKS_ANCHOR)
    with pytest.raises(TableError, match="ambiguous"):
        b.resolve("Gene")
    assert b.resolve("Block two / Gene").letter == "D"
    with pytest.raises(TableError, match="no column"):
        t.resolve("Biomarker")


def test_qualifier_policies(store):
    t = load_table(store, TRIAL_ANCHOR)
    excl, counts = t.numeric("Marker", "exclude_qualified")
    limit, _ = t.numeric("Marker", "use_reported_limit")
    assert counts["below_detection_limit"] == 3 and counts["not_available"] == 1
    assert int((~__import__("numpy").isnan(excl)).sum()) == 12 and int((~__import__("numpy").isnan(limit)).sum()) == 15
    with pytest.raises(TableError, match="qualifier_policy"):
        t.numeric("Marker", None)
    with pytest.raises(TableError, match="fail_on_qualified"):
        t.numeric("Marker", "fail_on_qualified")


# ---------------------------------------------------------------- operators


def test_grouped_rate_estimators(store):
    base = dict(operation="grouped_rate", input_evidence=[TRIAL_ANCHOR], population=TREATED, group_by=["Site"], parameters=RESPONDER)
    med = execute_spec(spec(aggregation="median_of_groups", **base), store, PID)
    pooled = execute_spec(spec("T002", aggregation="pooled", **base), store, PID)
    per = execute_spec(spec("T003", aggregation="per_group", **base), store, PID)
    assert med.status == "ok" and med.computed_value == pytest.approx(0.5)
    assert pooled.computed_value == pytest.approx(0.6)
    assert per.computed_value == {"S1": 0.5, "S2": 0.75, "S3": 0.5}
    assert med.computed_metadata["scale"] == "proportion" and med.computed_metadata["n_groups"] == 3
    assert med.lane == "builtin_operator" and len(med.code_hash) == 64 and TRIAL_ANCHOR in med.input_anchors


def test_grouped_rate_binomial_test_records_scipy_parameters(store):
    r = execute_spec(spec(operation="grouped_rate", input_evidence=[TRIAL_ANCHOR], population=TREATED, aggregation="pooled",
                          parameters={**RESPONDER, "binomial_test": {"null_proportion": 0.2, "alternative": "greater"},
                                      "confidence_interval": {"level": 0.95, "method": "wilson"}, "report": "p_value"}), store, PID)
    bt = r.computed_metadata["binomial_test"]
    assert bt["function"] == "scipy.stats.binomtest" and bt["alternative"] == "greater" and bt["k"] == 6 and bt["n"] == 10
    assert r.computed_value == pytest.approx(bt["pvalue"]) and 0 < r.computed_value < 0.01
    assert r.computed_metadata["confidence_interval"]["method"] == "wilson"


def test_cohort_count_distinct_per_group(store):
    r = execute_spec(spec(operation="cohort_count", input_evidence=[TRIAL_ANCHOR], group_by=["Arm"], parameters={"distinct": "Site"}), store, PID)
    assert r.computed_value == {"Control": 3, "Treated": 3}


def test_grouped_aggregate_logs_qualifiers(store):
    base = dict(operation="grouped_aggregate", input_evidence=[TRIAL_ANCHOR], population=TREATED, parameters={"column": "Marker", "statistic": "mean"})
    excl = execute_spec(spec(qualifier_policy="exclude_qualified", **base), store, PID)
    limit = execute_spec(spec("T002", qualifier_policy="use_reported_limit", **base), store, PID)
    assert excl.computed_value == pytest.approx((1.5 + 2.5 + 0.8 + 3.0 + 2.2 + 1.9 + 2.8 + 0.9) / 8)
    assert limit.computed_value == pytest.approx((1.5 + 2.5 + 0.1 + 0.8 + 3.0 + 2.2 + 1.9 + 0.1 + 2.8 + 0.9) / 10)
    counts = next(iter(excl.computed_metadata["qualifier_counts"].values()))
    assert counts["below_detection_limit"] == 2 and excl.computed_metadata["qualifier_policy"] == "exclude_qualified"


def test_log2_fold_change_vector_and_direction(store):
    base = dict(operation="log2_fold_change", input_evidence=[BLOCKS_ANCHOR], qualifier_policy="exclude_qualified")
    fwd = execute_spec(spec(parameters={"numerator": "Late", "denominator": "Early", "key_column": "D"}, **base), store, PID)
    rev = execute_spec(spec("T002", parameters={"numerator": "Early", "denominator": "Late"}, **base), store, PID)
    assert fwd.computed_value["row_numbers"] == [3, 4, 5, 6] and fwd.computed_value["keys"] == ["G3", "G1", "G4", "G2"]
    reported = ReportedValue(claim_id=1, text="FC", anchor=BLOCKS_ANCHOR, column=ReportedColumn(table=BLOCKS_ANCHOR, column="FC"))
    assert compare(fwd, reported, store=store).match_status == "exact_match"
    assert compare(rev, reported, store=store).match_status == "direction_reversed"
    good = execute_spec(spec("T003", parameters={"numerator": "Late", "denominator": "Early", "select": {"column": "D", "equals": "G1"}}, **base), store, PID)
    assert good.computed_value == pytest.approx(-1.0)


def test_binomial_se_from_literal_and_csv_lookup(store):
    lit = execute_spec(spec(operation="binomial_se", input_evidence=[P1], parameters={
        "k": {"literal": 6, "anchor": P1}, "n": {"literal": 10, "anchor": P1}}), store, PID)
    assert lit.computed_value == pytest.approx(math.sqrt(0.6 * 0.4 / 10))
    assert compare(lit, rv("± 0.15", 0.15)).match_status == "exact_match"
    csv = execute_spec(spec("T002", operation="binomial_se", input_evidence=[CSV_ANCHOR], parameters={
        "p": {"anchor": CSV_ANCHOR, "column": "controls_freq", "row": {"column": "allele", "equals": "E4"}},
        "n": {"anchor": CSV_ANCHOR, "column": "controls_n", "row": {"column": "allele", "equals": "E4"}}}), store, PID)
    assert csv.computed_value == pytest.approx(math.sqrt(0.15 * 0.85 / 200))


def test_contingency_and_two_group_tests_record_parameters(store):
    chi = execute_spec(spec(operation="contingency_test", input_evidence=[TRIAL_ANCHOR],
                            parameters={"row_column": "Arm", "col_column": "Responder", "method": "chi2", "correction": True}), store, PID)
    fis = execute_spec(spec("T002", operation="contingency_test", input_evidence=[TRIAL_ANCHOR],
                            parameters={"row_column": "Arm", "col_column": "Responder", "method": "fisher", "alternative": "two-sided"}), store, PID)
    assert chi.computed_metadata["table"] == [[4.0, 2.0], [4.0, 6.0]]
    assert chi.computed_metadata["test"]["correction"] is True and chi.computed_metadata["test"]["applies_correction"] is True
    assert fis.computed_metadata["test"]["function"] == "scipy.stats.fisher_exact" and 0 < fis.computed_value <= 1
    mwu = execute_spec(spec("T003", operation="two_group_test", input_evidence=[TRIAL_ANCHOR], qualifier_policy="exclude_qualified",
                            parameters={"value_column": "Score", "group_column": "Responder", "group_a": "Yes", "group_b": "No",
                                        "method": "mannwhitneyu", "alternative": "greater"}), store, PID)
    assert mwu.computed_metadata["test"]["alternative"] == "greater" and mwu.computed_metadata["test"]["use_continuity"] is True


def test_safe_eval_rejects_code():
    assert safe_eval("sqrt(p * (1 - p) / n)", {"p": 0.25, "n": 3}) == pytest.approx(0.25)
    for bad in ("__import__('os').system('x')", "p.__class__", "(lambda: 1)()", "[x for x in p]", "open('f')", "2 ** 999"):
        with pytest.raises((ValueError, SyntaxError)):
            safe_eval(bad, {"p": 1.0, "x": 1.0})


# ---------------------------------------------------------------- executor isolation


def test_per_test_timeout_and_isolation(store, monkeypatch, tmp_path):
    def slow(ctx, p):
        time.sleep(5)
        return OpResult(1.0)

    monkeypatch.setitem(OPERATORS, "slow_op", OperatorDef("slow_op", LookupParams, slow, lambda p: False))
    specs = [spec("T001", operation="slow_op", input_evidence=[P1], parameters={"value": {"literal": 6, "anchor": P1}}, execution_budget_seconds=1),
             spec("T002", operation="lookup_value", input_evidence=[P1], parameters={"value": {"literal": 6, "anchor": P1}}),
             spec("T003", operation="grouped_aggregate", input_evidence=[TRIAL_ANCHOR], parameters={"column": "NoSuchColumn", "statistic": "mean"},
                  qualifier_policy="exclude_qualified")]
    t0 = time.perf_counter()
    receipts = execute_paper(specs, store, PID, tmp_path / "ckpt")
    assert time.perf_counter() - t0 < 4
    assert [r.status for r in receipts] == ["timeout", "ok", "missing_data"]
    assert receipts[1].computed_value == 6.0 and "NoSuchColumn" in receipts[2].stderr


def test_checkpoints_are_reused_only_for_identical_specs(store, monkeypatch, tmp_path):
    calls = []
    real = executor_mod.execute_spec
    monkeypatch.setattr(executor_mod, "execute_spec", lambda s, st, pid: calls.append(s.test_id) or real(s, st, pid))
    s1 = spec(operation="lookup_value", input_evidence=[P1], parameters={"value": {"literal": 6, "anchor": P1}})
    first = execute_paper([s1], store, PID, tmp_path)
    again = execute_paper([s1], store, PID, tmp_path)
    changed = execute_paper([s1.model_copy(update={"parameters": {"value": {"literal": 10, "anchor": P1}}})], store, PID, tmp_path)
    assert calls == ["T001", "T001"] and first[0].run_id == again[0].run_id != changed[0].run_id
    assert changed[0].computed_value == 10.0


def test_codegen_and_supplied_code_never_run_without_docker(store, monkeypatch, tmp_path):
    monkeypatch.setattr(executor_mod, "docker_available", lambda: False)
    monkeypatch.setattr(sandbox, "docker_available", lambda: False)
    r = execute_spec(spec(operation="codegen", input_evidence=[TRIAL_ANCHOR]), store, PID)
    assert (r.lane, r.status, r.reason) == ("disabled", "cannot_run", "isolation_unavailable") and r.computed_value is None
    (tmp_path / "analysis.py").write_text("import os\nos.system('echo pwned')\n", encoding="utf-8")
    [code] = sandbox.supplied_code_receipts(PID, tmp_path, ["analysis.py"])
    assert (code.status, code.reason, code.claim_id) == ("cannot_run", "isolation_unavailable", None)


def test_docker_command_is_locked_down(tmp_path):
    cmd = sandbox.build_docker_command(tmp_path, ["python", "main.py"])
    for flag in ("--read-only", "--network=none", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=64", "--memory=512m"):
        assert flag in cmd
    assert any(part.endswith(":/work:ro") for part in cmd)


# ---------------------------------------------------------------- comparator


def _ok(value, scale="raw", test_id="T001"):
    return ExecutionReceipt(run_id=f"R-{test_id}", test_id=test_id, claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                            status="ok", computed_value=value, computed_metadata={"scale": scale}, duration_ms=1)


@pytest.mark.parametrize("computed,scale,text,value,unit,relation,expected", [
    (0.728726, "proportion", "73%", 73, "percent", "=", "exact_match"),
    (0.6318, "proportion", "73%", 73, "percent", "=", "mismatch"),
    (0.7349, "proportion", "73%", 73, "percent", "=", "exact_match"),     # 73.49 still prints as 73
    (0.7365, "proportion", "73%", 73, "percent", "=", "tolerance_match"),
    (-0.9466, "raw", "0.95", 0.95, "raw", "=", "direction_reversed"),
    (0.5, "raw", "2.0", 2.0, "raw", "=", "direction_reversed"),   # inverted ratio
    (4.62e-5, "raw", "4.6 × 10−5", 4.6e-5, "raw", "=", "exact_match"),
    (5.0e-5, "raw", "4.6 × 10−5", 4.6e-5, "raw", "=", "mismatch"),
    (1e-100, "raw", "P < 10−96", 1e-96, "raw", "<", "exact_match"),
    (1e-90, "raw", "P < 10−96", 1e-96, "raw", "<", "mismatch"),
    (0.9914, "proportion", ">99%", 99, "percent", ">", "exact_match"),
    (30.26, "raw", "30%", 30, "percent", "=", "exact_match"),
    (0.0407543, "raw", "4.1%", 4.1, "percent", "=", "exact_match"),  # raw fraction for a printed percent: a unit slip
    (0.0600, "raw", "4.1%", 4.1, "percent", "=", "mismatch"),         # ...but a different number still fails
    (0.9, "raw", "0.9%", 0.9, "percent", "=", "exact_match"),         # the literal reading wins when it matches
    (0.9914, "raw", ">99%", 99, "percent", ">", "exact_match"),       # raw fraction against a printed bound
    (0.9814, "raw", ">99%", 99, "percent", ">", "mismatch"),
    (0.1739, "proportion", "22", 22, "count", "=", "unassessable"),   # a rate bound to a printed count
    (22, "count", "17%", 17, "percent", "=", "unassessable"),
    (22, "count", "22", 22, "count", "=", "exact_match"),
])
def test_comparator_scalar_cases(computed, scale, text, value, unit, relation, expected):
    status, _, notes = compare_scalar(computed, rv(text, value, unit, relation=relation), scale)
    assert status == expected, notes


def test_comparator_groups_failures_and_alternatives():
    grouped = _ok({"S1": 0.5, "S2": 0.75}, "proportion")
    assert compare(grouped, rv("75%", 75, "percent", group="s2")).match_status == "exact_match"
    assert compare(grouped, rv("75%", 75, "percent")).match_status == "unassessable"
    failed = ExecutionReceipt(run_id="R2", test_id="T002", claim_id=1, lane="disabled", code_hash="0" * 64,
                              status="cannot_run", reason="isolation_unavailable", duration_ms=0)
    res = compare(failed, rv("50%", 50, "percent"))
    assert res.match_status == "unassessable" and "isolation_unavailable" in res.notes
    pooled, median = _ok(0.6, "proportion"), _ok(0.5, "proportion", "T002")
    res = compare(pooled, rv("50%", 50, "percent"), alternatives=[(median, "median of site rates")])
    assert res.match_status == "compatible_under_assumption" and "T002" in res.notes


# ---------------------------------------------------------------- validator


def _check(store, s, reported=()):
    return SpecValidator(store, PID).validate(s, list(reported))


def test_validator_accepts_a_good_spec(store):
    s = spec(operation="grouped_rate", input_evidence=[TRIAL_ANCHOR], population=TREATED, group_by=["Site"],
             aggregation="median_of_groups", parameters=RESPONDER)
    assert _check(store, s) == []


@pytest.mark.parametrize("change,needle", [
    ({"input_evidence": [f"{PID}:data/trial.xlsx:Nope"]}, "does not exist"),
    ({"method_evidence": []}, "method_evidence is empty"),
    ({"input_evidence": ["other_paper:paper.pdf:p1"]}, "another paper"),
    ({"group_by": ["Hospital"]}, "no column 'Hospital'"),
    ({"population": {"filters": [{"column": "Arm", "op": "==", "value": "Placebo"}]}}, "never occur"),
    ({"aggregation": "median_of_groups", "group_by": []}, "needs group_by"),
    ({"operation": "magic_stats"}, "unknown operation"),
    ({"parameters": {"event": [{"column": "Responder", "op": "==", "value": "Yes"}], "colour": "red"}}, "Extra inputs"),
])
def test_validator_rejections(store, change, needle):
    base = dict(operation="grouped_rate", input_evidence=[TRIAL_ANCHOR], population=TREATED, group_by=["Site"],
                aggregation="median_of_groups", parameters=RESPONDER)
    base.update(change)
    errors = _check(store, spec(**base))
    assert any(needle in e for e in errors), errors


def test_validator_requires_qualifier_policy_and_same_block_keys(store):
    agg = spec(operation="grouped_aggregate", input_evidence=[TRIAL_ANCHOR], parameters={"column": "Marker", "statistic": "mean"})
    assert any("qualifier_policy" in e for e in _check(store, agg))
    cross = spec(operation="log2_fold_change", input_evidence=[BLOCKS_ANCHOR], qualifier_policy="exclude_qualified",
                 parameters={"numerator": "Late", "denominator": "Early", "select": {"column": "A", "equals": "G1"}})
    assert any("different side-by-side block" in e for e in _check(store, cross))


def test_validator_grounds_literals_and_blocks_leakage(store):
    unprinted = spec(operation="binomial_se", input_evidence=[P1], parameters={"k": {"literal": 7, "anchor": P1}, "n": {"literal": 10, "anchor": P1}})
    assert any("not printed" in e for e in _check(store, unprinted))
    target = rv("50%", 50, "percent", test_id="T001")
    leak = spec(operation="formula", input_evidence=[P1], parameters={"expression": "x", "variables": {"x": {"literal": 50, "anchor": P1}}})
    assert any("target leakage" in e for e in _check(store, leak, [target]))
    leak2 = spec(operation="formula", input_evidence=[P1], parameters={"expression": "0.5 + 0 * k",
                                                                      "variables": {"k": {"literal": 6, "anchor": P1}}})
    assert any("target leakage" in e for e in _check(store, leak2, [target]))
    with pytest.raises(ValueError, match="target leakage"):
        spec(operation="formula", input_evidence=[P1], parameters={"expected_value": 0.5})


def test_reported_values_must_be_printed_at_their_anchor(store):
    assert validate_reported(rv("50%", 50, "percent"), store, PID) == []
    assert validate_reported(rv("± 0.15", 0.15), store, PID) == []
    assert any("not printed" in e for e in validate_reported(rv("61%", 61, "percent"), store, PID))
    assert any("does not appear" in e for e in validate_reported(rv("50%", 5, "percent"), store, PID))
    assert any("does not exist" in e for e in validate_reported(rv("50%", 50, "percent", anchor=f"{PID}:paper.pdf:p9"), store, PID))


# ---------------------------------------------------------------- text grounding


def test_text_normalization_and_numbers():
    assert normalize("Com￾mission sys­temic 10−96") == "Commission systemic 10-96"
    assert contains("The alele fre-\nquency of APOE was 0.50 t 0.06", "allele frequency of APOE", fuzzy=True)
    assert not contains("The response rate was 50%.", "response rate was 61%")
    values = dict(printed_numbers("p = 4.6 × 10−5 and P < 10−96, n = 1,005, rate 72.87%"))
    assert values[4.6e-5] == pytest.approx(0.5e-6) and 1e-96 in values and values[1005.0] == 0.5 and values[72.87] == pytest.approx(0.005)
    assert half_unit("± 0.06", 0.06) == pytest.approx(0.005) and half_unit("73%", 74) is None
    assert number_printed_in(812, "only 7 of 812 healthy controls") and not number_printed_in(813, "only 7 of 812")
