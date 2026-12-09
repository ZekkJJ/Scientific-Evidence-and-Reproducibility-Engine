"""One recomputed number can equal at most one of several different printed numbers: the extra bindings are the
compiler's mistake, never findings about the paper (seen live: a stage-II median graded against the stage-I, II and
III figures; a total graded against each of its parts)."""

from __future__ import annotations

from reviewer.execution.comparator import AMBIGUOUS, compare_bound, is_ambiguous
from reviewer.execution.receipts import ExecutionReceipt, ReportedValue


def receipt(value, scale="raw") -> ExecutionReceipt:
    return ExecutionReceipt(run_id="R-T001", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                            status="ok", computed_value=value, computed_metadata={"scale": scale}, duration_ms=1)


def rv(text, value, unit="raw", **kw) -> ReportedValue:
    return ReportedValue(claim_id=1, test_id="T001", text=text, value=value, unit=unit, anchor="P:paper.pdf:p1", **kw)


def statuses(results):
    return [r.match_status for r in results]


def test_a_sibling_mismatch_next_to_a_match_is_not_a_finding():
    out = compare_bound(receipt(0.7287, "proportion"), [rv("73%", 73, "percent"), rv("78%", 78, "percent"),
                                                         rv("43%", 43, "percent")])
    assert statuses(out) == ["exact_match", "unassessable", "unassessable"]
    assert all(is_ambiguous(r) for r in out[1:]) and "'73%'" in out[1].notes and "different quantity" in out[1].notes


def test_no_sibling_matching_leaves_all_of_them_unassessable():
    out = compare_bound(receipt(127.0, "count"), [rv("147", 147, "count"), rv("134", 134, "count")])
    assert statuses(out) == ["unassessable", "unassessable"] and "matches none" in out[0].notes
    assert out[0].notes.startswith(AMBIGUOUS) and "[mismatch:" in out[0].notes  # the raw comparison stays on record


def test_the_same_number_printed_twice_is_one_quantity_and_a_mismatch_stands():
    out = compare_bound(receipt(0.62, "raw"), [rv("50%", 50, "percent"), rv("0.50", 0.5), rv("0.5", 0.5)])
    assert statuses(out) == ["mismatch", "mismatch", "mismatch"]


def test_a_single_binding_is_compared_as_before():
    assert statuses(compare_bound(receipt(1.441), [rv("1.51", 1.51)])) == ["mismatch"]


def test_one_value_per_group_is_not_ambiguous():
    out = compare_bound(receipt({"I": 0.43, "II": 0.70, "III": 0.78}, "proportion"),
                        [rv("43%", 43, "percent", group="I"), rv("73%", 73, "percent", group="II"),
                         rv("78%", 78, "percent", group="III")])
    assert statuses(out) == ["exact_match", "mismatch", "exact_match"]


def test_bounds_and_erratum_pairs_are_left_alone():
    out = compare_bound(receipt(0.03), [rv("P < 0.05", 0.05, relation="<"), rv("0.003", 0.003, role="corrected"),
                                        rv("0.03", 0.03, role="original")])
    assert statuses(out) == ["exact_match", "mismatch", "exact_match"]


def test_values_of_another_kind_are_not_rival_siblings():
    # a count can never equal a percent: those bindings are set aside already, so the count's mismatch stands
    out = compare_bound(receipt(658.0, "count"), [rv("805", 805, "count"), rv("82%", 82, "percent"), rv("47%", 47, "percent")])
    assert statuses(out) == ["mismatch", "unassessable", "unassessable"] and not any(is_ambiguous(r) for r in out)


def test_a_printed_p_value_is_compared_with_the_tests_own_p_value_not_its_statistic():
    # a paired t test reports t = 75.7; 'p < .0001' was graded against 75.7 and called a failed check
    r = receipt(75.73)
    r = r.model_copy(update={"computed_metadata": {"scale": "raw", "test": {"statistic": 75.73, "pvalue": 1e-300}}})
    out = compare_bound(r, [rv("t = 35.69", 35.69), rv("p < .0001", 0.0001, relation="<")])
    assert statuses(out) == ["mismatch", "exact_match"]  # the statistic still fails: a test's p-value is no binding slip
    assert "own p-value" in out[1].notes
    corr = receipt(0.17).model_copy(update={"computed_metadata": {"scale": "raw", "test": {"statistic": 0.17, "pvalue": 0.0268}}})
    assert statuses(compare_bound(corr, [rv("rho = 0.17", 0.17), rv("P = 0.027", 0.027)])) == ["exact_match", "exact_match"]
