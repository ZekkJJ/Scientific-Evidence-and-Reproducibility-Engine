"""Deterministic repairs of the compiler's draft: each saves a correct test or a printed value that a mechanical
slip would otherwise throw away, and none of them lets a test see the value it recomputes.

The slips come from live runs: values cited at a whole CSV table (13 values of one paper dropped), the inputs of an
arithmetic check bound to the check ('12% (18 of 149)': three tests of one paper rejected as leakage), a number
written into a test's description, a printed value given together with its column, and CSV cells cited the way
spreadsheet cells are."""

from __future__ import annotations

import pytest

from reviewer.compiler.claims import DraftReportedValue
from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.methodology import _reported
from reviewer.compiler.validation import (SpecValidator, locate_in_table, mask_prose_leaks, reanchor_reported,
                                          unlink_inputs, validate_reported)
from reviewer.execution.receipts import ReportedValue
from reviewer.execution.tables import cell_value
from tests.synthetic_store import CSV_ANCHOR, P1, PID, TRIAL_ANCHOR, build_store


@pytest.fixture()
def store(tmp_path):
    return build_store(tmp_path, extra_pages={3: {"text": "Five patients withdrew before the first visit.", "page_class": "text"}})


def rv(text, value, anchor, *, unit="raw", test_id=None, group=None) -> ReportedValue:
    return ReportedValue(claim_id=1, text=text, value=value, unit=unit, anchor=anchor, test_id=test_id, group=group)


# ---------------------------------------------------------------- values cited at a whole table


def test_a_value_cited_at_a_whole_csv_is_recited_at_the_line_that_prints_it(store):
    # data/alleles.csv: line 2 "E2,0.05,120,0.08,200", line 3 "E4,0.40,120,0.15,200"
    v = rv("0.40", 0.40, CSV_ANCHOR)
    assert validate_reported(v, store, PID) == []  # the table's own excerpt is only "CSV"
    assert reanchor_reported(v, store).anchor == f"{CSV_ANCHOR}:L3"
    # a number printed in several rows: the row naming the value's group wins
    assert reanchor_reported(rv("120", 120, CSV_ANCHOR, group="E4"), store).anchor == f"{CSV_ANCHOR}:L3"
    # printed in two rows and no label to tell them apart: keep the table-level anchor rather than guess a row
    assert reanchor_reported(rv("120", 120, CSV_ANCHOR), store).anchor == CSV_ANCHOR
    # a number the table does not hold is still dropped, and is not re-cited
    missing = rv("0.99", 0.99, CSV_ANCHOR)
    assert validate_reported(missing, store, PID) and reanchor_reported(missing, store).anchor == CSV_ANCHOR


def test_a_value_cited_at_a_sheet_is_recited_at_its_cell(store):
    # Trial sheet: P05's Score (column F, sheet row 8) is the only 14; the ID "P14" is not the number 14
    assert locate_in_table(rv("14", 14, TRIAL_ANCHOR), store) == (True, f"{TRIAL_ANCHOR}!F8")
    assert reanchor_reported(rv("14", 14, TRIAL_ANCHOR), store).anchor == f"{TRIAL_ANCHOR}!F8"
    # values cited at a page or a cell are left alone
    assert reanchor_reported(rv("50%", 50, P1, unit="percent"), store).anchor == P1


def test_csv_cells_resolve_like_spreadsheet_cells(store):
    a = store.resolve(f"{CSV_ANCHOR}!C3")  # column C of record 3: the E4 row's cases_n
    assert a is not None and a.source_type == "excel_cell" and a.location["line"] == 3
    assert cell_value(store, f"{CSV_ANCHOR}!C3") == ("120", f"{CSV_ANCHOR}!C3")
    assert store.resolve(f"{CSV_ANCHOR}!C9") is None and store.resolve(f"{CSV_ANCHOR}!Z2") is None
    assert store.resolve(f"{CSV_ANCHOR}:L3").content_excerpt == "E4,0.40,120,0.15,200"  # line anchors unchanged


# ---------------------------------------------------------------- the inputs of an arithmetic check


def formula(expression: str, **literals) -> SIRTestSpec:
    return SIRTestSpec(test_id="T001", claim_id=1, operation="formula", input_evidence=[P1], method_evidence=[P1],
                       description="share of treated patients who responded",
                       parameters={"expression": expression, "scale": "percent",
                                   "variables": {n: {"literal": v, "anchor": P1} for n, v in literals.items()}})


def test_printed_inputs_bound_to_an_arithmetic_check_are_unbound_not_rejected(store):
    # page 1 prints "6 of 10 treated patients responded"; the check recomputes the share from 6 and 10
    spec = formula("k / n * 100", k=6, n=10)
    reported = [rv("50%", 50, P1, unit="percent", test_id="T001"), rv("6", 6, P1, test_id="T001"),
                rv("10", 10, P1, test_id="T001")]
    validator = SpecValidator(store, PID)
    assert any("target leakage" in e for e in validator.validate(spec, reported))  # before: rejected
    notes = unlink_inputs(spec, reported)
    assert len(notes) == 2 and [r.test_id for r in reported] == ["T001", None, None]
    assert validator.validate(spec, reported) == []


def test_a_check_that_only_copies_a_printed_number_is_still_rejected(store):
    validator = SpecValidator(store, PID)
    # one input, and the expression just returns it: the leakage rule stands
    copy = formula("k * 1", k=6)
    reported = [rv("6", 6, P1, test_id="T001"), rv("50%", 50, P1, unit="percent", test_id="T001")]
    assert unlink_inputs(copy, reported) == [] and [r.test_id for r in reported] == ["T001", "T001"]
    assert any("target leakage" in e for e in validator.validate(copy, reported))
    # every bound value is an input: nothing would be left to compare, so nothing is unbound
    only_inputs = [rv("6", 6, P1, test_id="T001"), rv("10", 10, P1, test_id="T001")]
    assert unlink_inputs(formula("k / n * 100", k=6, n=10), only_inputs) == []


# ---------------------------------------------------------------- prose, value-and-column, number words


def test_a_bound_value_written_into_a_tests_prose_is_masked(store):
    bound = [rv("50%", 50, P1, unit="percent", test_id="T001")]
    raw = {"test_id": "T001", "description": "median over sites of the response rate (50%)",
           "assumptions": ["sites weigh equally, so the result is 0.50", "no site is excluded"]}
    out = mask_prose_leaks(raw, bound)
    assert "50" not in out["description"] and "[masked]" in out["description"]
    assert out["assumptions"][0].endswith("[masked]") and out["assumptions"][1] == "no site is excluded"
    assert raw["description"].endswith("(50%)")  # the draft itself is not changed
    assert mask_prose_leaks({"description": "median over sites"}, bound) == {"description": "median over sites"}


def test_a_printed_value_given_with_its_column_keeps_the_value():
    draft = DraftReportedValue(text="50%", value=50, unit="percent", anchor=P1,
                               column={"table": TRIAL_ANCHOR, "column": "Score"})
    out = _reported(draft, 1)
    assert out.value == 50 and out.column is None


def test_a_count_printed_as_a_word_is_a_printed_value(store):
    assert validate_reported(rv("Five", 5, f"{PID}:paper.pdf:p3", unit="count"), store, PID) == []
    assert validate_reported(rv("Five", 6, f"{PID}:paper.pdf:p3", unit="count"), store, PID)  # wrong number


# ---------------------------------------------------------------- a single-cell read of the wrong row


def lookup_receipt(cell: str, value: float):
    from reviewer.execution.receipts import ExecutionReceipt

    return ExecutionReceipt(run_id="R-T001", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                            status="ok", computed_value=value, input_anchors=[cell], duration_ms=1,
                            computed_metadata={"scale": "raw", "operation": "lookup_value", "cell": cell})


def test_a_cell_knows_its_row_label_and_column_header(store):
    from reviewer.execution.tables import cell_labels

    assert cell_labels(store, f"{TRIAL_ANCHOR}!F8") == {"row_label": "P05", "column_header": "Score"}
    assert cell_labels(store, f"{CSV_ANCHOR}!B3") == {"row_label": "E4", "column_header": "cases_freq"}
    assert cell_labels(store, P1) == {}


def test_a_lookup_of_the_wrong_row_is_not_a_contradiction(store):
    # found live: a test read S8!B3 (row 'amyloid.1') where the printed -0.04 sits two rows down (row 'nft.3'),
    # and the claim came out Contradicted although the paper is right
    from reviewer.execution.comparator import WRONG_CELL, compare

    printed = rv("14", 14, f"{PID}:paper.pdf:p1", test_id="T001")
    res = compare(lookup_receipt(f"{TRIAL_ANCHOR}!F7", 8.0), printed, store=store)  # P04's score; P05's 14 is in F8
    assert res.match_status == "unassessable" and res.notes.startswith(WRONG_CELL)
    assert f"{TRIAL_ANCHOR}!F8 (row 'P05', column 'Score')" in res.notes and "mismatch" in res.notes
    # a printed value the table does not hold stays a mismatch: the cell may be right and the paper wrong
    assert compare(lookup_receipt(f"{TRIAL_ANCHOR}!F7", 8.0), rv("99", 99, P1, test_id="T001"), store=store).match_status == "mismatch"
    # without the store, or for a computed (not looked-up) value, nothing changes
    assert compare(lookup_receipt(f"{TRIAL_ANCHOR}!F7", 8.0), printed).match_status == "mismatch"
    computed = lookup_receipt(f"{TRIAL_ANCHOR}!F7", 8.0).model_copy(update={"computed_metadata": {"scale": "raw", "operation": "grouped_aggregate"}})
    assert compare(computed, printed, store=store).match_status == "mismatch"


def test_the_lookup_operator_records_what_the_cell_is(store):
    from reviewer.execution.executor import execute_spec

    spec = SIRTestSpec(test_id="T001", claim_id=1, operation="lookup_value", input_evidence=[TRIAL_ANCHOR],
                       method_evidence=[P1], parameters={"value": {"anchor": f"{TRIAL_ANCHOR}!F8"}})
    r = execute_spec(spec, store, PID)
    assert r.status == "ok" and r.computed_value == 14
    assert r.computed_metadata["cell"] == f"{TRIAL_ANCHOR}!F8" and r.computed_metadata["row_label"] == "P05"


# ---------------------------------------------------------------- slips found in the 2026-12-09 run


def scalar_receipt(value, scale="raw", operation="formula"):
    from reviewer.execution.receipts import ExecutionReceipt

    return ExecutionReceipt(run_id="R-T001", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                            status="ok", computed_value=value, duration_ms=1,
                            computed_metadata={"scale": scale, "operation": operation})


def test_a_value_printed_as_approximate_matches_within_ten_percent():
    # 'nearly 50%' of patients under 35, recomputed as 47.37%: the paper is right, it said nearly
    from reviewer.execution.comparator import compare

    assert compare(scalar_receipt(47.3684, "percent"), rv("nearly 50%", 50, P1, unit="percent")).match_status == "tolerance_match"
    assert compare(scalar_receipt(2.8), ReportedValue(claim_id=1, text="2.6", value=2.6, relation="~", anchor=P1)).match_status == "tolerance_match"
    # the hedge widens the band to 10%, no further; and an unhedged value keeps the printed precision
    assert compare(scalar_receipt(43.0, "percent"), rv("nearly 50%", 50, P1, unit="percent")).match_status == "mismatch"
    assert compare(scalar_receipt(47.3684, "percent"), rv("50%", 50, P1, unit="percent")).match_status == "mismatch"


def test_a_proportion_whose_complement_matches_is_not_a_contradiction():
    # the share of controls testing positive (0.86%) checked against the printed specificity '>99%'
    from reviewer.execution.comparator import COMPLEMENT, compare

    spec = ReportedValue(claim_id=1, text=">99%", value=99, unit="percent", relation=">", anchor=P1)
    res = compare(scalar_receipt(0.00862069, "proportion"), spec)
    assert res.match_status == "unassessable" and res.notes.startswith(COMPLEMENT) and "0.991379" in res.notes
    assert compare(scalar_receipt(0.25, "proportion"), rv("75%", 75, P1, unit="percent")).match_status == "unassessable"
    # a complement that does not match either, and counts or raw statistics, stay mismatches
    assert compare(scalar_receipt(0.40, "proportion"), rv("75%", 75, P1, unit="percent")).match_status == "mismatch"
    assert compare(scalar_receipt(25.0), rv("75", 75, P1)).match_status == "mismatch"


def test_a_sum_over_a_column_with_subtotal_rows_counts_each_unit_once():
    from reviewer.execution.operators import subtotal_positions

    # three groups of stages, each followed by its 'I-III' subtotal (a supplementary table, 2 x 1005 when summed whole)
    col = [32, 114, 63, 209, 77, 191, 120, 388, 5, 29, 11, 45]
    assert subtotal_positions(col) == [3, 7, 11]
    assert subtotal_positions(col + [642]) == [3, 7, 11, 12]  # and a grand total last
    assert subtotal_positions([4, 5, 6, 15]) == [3]  # one block of three parts and its total
    # no exclusion unless the whole column follows the pattern, or for a lone row that could be a coincidence
    assert subtotal_positions([32, 114, 63, 209, 7]) == []
    assert subtotal_positions([1, 2, 3]) == []
    assert subtotal_positions([10, 20, 30, 40]) == []


def test_the_sum_check_operator_reports_the_subtotal_rows_it_left_out(tmp_path, monkeypatch):
    from reviewer.execution.executor import execute_spec
    from tests import synthetic_store

    rows = [("E2", 3), ("E3", 4), ("E2-E3", 7), ("E4", 5), ("E5", 6), ("E4-E5", 11)]
    header = "allele,cases_freq,cases_n,controls_freq,controls_n"
    monkeypatch.setattr(synthetic_store, "CSV_TEXT", "\n".join([header] + [f"{a},0.1,{n},0.1,200" for a, n in rows]) + "\n")
    store = synthetic_store.build_store(tmp_path)
    spec = SIRTestSpec(test_id="T001", claim_id=1, operation="sum_check", input_evidence=[CSV_ANCHOR], method_evidence=[P1],
                       parameters={"column": "cases_n"})
    r = execute_spec(spec, store, PID)
    assert r.status == "ok" and r.computed_value == 18
    assert r.computed_metadata["subtotal_rows_excluded"] == [4, 7] and r.computed_metadata["sum_with_subtotals"] == 36


def test_a_lookup_written_with_table_instead_of_anchor_is_the_same_reference():
    # a re-check's corrected test wrote {"table": ...}; it was rejected and the value was left unchecked
    from reviewer.execution.operators import ValueRef

    ref = ValueRef.model_validate({"table": CSV_ANCHOR, "column": "cases_n", "row": {"column": "allele", "equals": "E4"}})
    assert ref.anchor == CSV_ANCHOR and ref.column == "cases_n"
    with pytest.raises(ValueError):
        ValueRef.model_validate({"table": CSV_ANCHOR, "anchor": P1, "column": "cases_n", "row": {"column": "allele", "equals": "E4"}})


def test_a_formula_reading_one_cell_twice_is_rejected(store):
    # live: a share computed as low_n / total_n with both bound to the low group's count gave 100% and 258%
    from reviewer.compiler.validation import SpecValidator

    ref = {"anchor": CSV_ANCHOR, "column": "cases_n", "row": {"column": "allele", "equals": "E4"}}
    spec = SIRTestSpec(test_id="T001", claim_id=1, operation="formula", input_evidence=[CSV_ANCHOR], method_evidence=[P1],
                       parameters={"expression": "a / b * 100", "variables": {"a": ref, "b": dict(ref)}})
    errors = SpecValidator(store, PID).validate(spec)
    assert any("'a' and 'b' read the same value" in e for e in errors)
    other = dict(ref, row={"column": "allele", "equals": "E2"})
    ok = spec.model_copy(update={"parameters": {"expression": "a / b * 100", "variables": {"a": ref, "b": other}}})
    assert not any("read the same value" in e for e in SpecValidator(store, PID).validate(ok))


# ---------------------------------------------------------------- slips found on five papers from other fields


def test_a_failed_bound_beside_a_matched_value_describes_another_quantity():
    # 'Spearman's rho > 0.96, P < 0.001': a test computing rho was also graded against the p-value bound
    from reviewer.execution.comparator import AMBIGUOUS, compare_bound

    rho = ReportedValue(claim_id=1, text="> 0.96", value=0.96, relation=">", anchor=P1)
    p = ReportedValue(claim_id=1, text="P < 0.001", value=0.001, relation="<", anchor=P1)
    res = compare_bound(scalar_receipt(0.960575), [rho, p])
    assert res[0].match_status == "exact_match"
    assert res[1].match_status == "unassessable" and res[1].notes.startswith(AMBIGUOUS)
    # a bound that is the only binding, or that fails while nothing matched, is still compared
    assert compare_bound(scalar_receipt(0.04), [p])[0].match_status == "mismatch"
    assert compare_bound(scalar_receipt(0.5), [rho, p])[1].match_status == "mismatch"


def test_a_negative_change_matches_an_unsigned_decrease():
    # 'reducing surface runoff risk by 9% (22.8 to 20.8)' recomputed as -8.77%; '0.355 fewer ideas' as -0.355
    from reviewer.execution.comparator import compare_bound

    nine = rv("9%", 9, P1, unit="percent")
    ctx = "For atrazine, reducing surface runoff risk by 9% (22.8 to 20.8) changes the score."
    res = compare_bound(scalar_receipt(-8.77193, "percent"), [nine], context=ctx)[0]
    assert res.match_status == "exact_match" and "size of a decrease" in res.notes  # 8.77 rounds to the printed 9
    fewer = rv("0.355", 0.355, P1)
    assert compare_bound(scalar_receipt(-0.355), [fewer], context="generated 0.355 and 0.283 fewer ideas")[0].match_status == "exact_match"
    # no decrease word, an explicit sign, or no context: the reversal stands
    assert compare_bound(scalar_receipt(-8.77193, "percent"), [nine], context="EIQ changed by 9% overall")[0].match_status == "direction_reversed"
    assert compare_bound(scalar_receipt(-0.355), [rv("+0.355", 0.355, P1)], context="0.355 fewer")[0].match_status == "direction_reversed"
    assert compare_bound(scalar_receipt(-0.355), [fewer])[0].match_status == "direction_reversed"


def test_a_value_that_matches_after_a_metric_prefix_change_is_a_unit_slip():
    # bead precision 'better than 50 nm' recomputed as 48000 from a file in picometres
    from reviewer.execution.comparator import UNIT_SCALE, compare

    bound = ReportedValue(claim_id=1, text="50 nm", value=50, relation="<", anchor=P1)
    res = compare(scalar_receipt(48000.0), bound)
    assert res.match_status == "unassessable" and res.notes.startswith(UNIT_SCALE) and "10^-3" in res.notes
    assert compare(scalar_receipt(0.0123), rv("12.3", 12.3, P1)).match_status == "unassessable"
    assert compare(scalar_receipt(0.96), ReportedValue(claim_id=1, text="P < 0.001", value=0.001, relation="<", anchor=P1)).match_status == "mismatch"
    # a different number, or a percent, is not reinterpreted
    assert compare(scalar_receipt(48000.0), rv("31", 31, P1)).match_status == "mismatch"
    assert compare(scalar_receipt(0.31, "proportion"), rv("3.1%", 3.1, P1, unit="percent")).match_status == "mismatch"


def test_a_group_named_with_its_variable_finds_the_computed_group():
    from reviewer.execution.comparator import _pick_group

    computed = {"1": 24, "1.9": 4, "2.1": 28, "3": 60}
    assert _pick_group(computed, "P=1") == (24, "") and _pick_group(computed, "P = 2.1") == (28, "")
    assert _pick_group({"Stage II": 5}, "stage  ii") == (5, "")
    assert _pick_group(computed, "total")[0] is None


def test_group_labels_must_occur_in_their_column(store):
    # live: group 'mixed' where the data say 'mixed-anonymous' ran on an empty group; now the repair call sees the labels
    from reviewer.compiler.validation import SpecValidator

    def spec(a, b):
        return SIRTestSpec(test_id="T001", claim_id=1, operation="two_group_test", input_evidence=[CSV_ANCHOR],
                           method_evidence=[P1], qualifier_policy="exclude_qualified",
                           parameters={"value_column": "cases_n", "group_column": "allele", "group_a": a, "group_b": b,
                                       "method": "ttest_welch"})
    errors = SpecValidator(store, PID).validate(spec("E2", "mixed"))
    assert any("parameters.group_b" in e and "'mixed'" in e and "E4" in e for e in errors)
    assert not any("parameters.group_" in e for e in SpecValidator(store, PID).validate(spec("E2", "E4")))


def test_a_failed_value_of_another_kind_beside_a_match_is_a_binding_slip():
    # 'P < 0.001' matched an exact binomial p-value; '7 of 99' (a count) was bound to the same test and failed
    from reviewer.execution.comparator import AMBIGUOUS, compare_bound

    p = ReportedValue(claim_id=1, text="P < 0.001", value=0.001, relation="<", anchor=P1)
    count = rv("7 of 99", 7, P1, unit="count")
    res = compare_bound(scalar_receipt(9.97e-06), [p, count])
    assert res[0].match_status == "exact_match"
    assert res[1].match_status == "unassessable" and res[1].notes.startswith(AMBIGUOUS) and "another kind" in res[1].notes
    # without a match beside it the count's failure stands
    assert compare_bound(scalar_receipt(9.97e-06), [count])[0].match_status == "mismatch"


def test_the_compiler_sees_the_supplied_code_as_numbered_lines(tmp_path):
    from reviewer.compiler.context import build_code_block
    from types import SimpleNamespace

    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "fit.R").write_text("d <- read.csv('x.csv')\n\nd <- subset(d, rate < 20)\nsummary(lm(y ~ x, d))\n",
                                               encoding="utf-8")
    index = SimpleNamespace(root_dir=str(tmp_path), anchors=[],
                            files=[SimpleNamespace(kind="code", source_path="code/fit.R"),
                                   SimpleNamespace(kind="doc", source_path="README.md")])
    store = SimpleNamespace(indexes={"p": index})
    block = build_code_block(store, "p")
    assert "cite lines as p:code/fit.R:L<n>" in block and "L3: d <- subset(d, rate < 20)" in block
    assert "L2:" not in block and "README" not in block
    short = build_code_block(store, "p", budget=60)
    assert "more lines not shown" in short


def test_a_starred_p_value_in_a_figure_key_is_not_a_reported_result():
    # Mathys-type legend: '***P = 0.001, *P = 0.05' defines the stars; a test's p-value is not graded against it
    from types import SimpleNamespace
    from reviewer.execution.comparator import SIG_KEY, _significance_keys, compare, significance_key

    page_text = "individuals; z-score, Poisson mixed model; ***P = 0.001, *P = 0.05, corresponding P value"
    store = SimpleNamespace(resolve=lambda a: SimpleNamespace(content_excerpt=page_text))
    key = ReportedValue(claim_id=1, text="P = 0.05", value=0.05, relation="=", anchor=P1)
    assert significance_key(key, store)
    res = [compare(scalar_receipt(5.53e-09), key)]
    _significance_keys([key], res, store)
    assert res[0].match_status == "unassessable" and res[0].notes.startswith(SIG_KEY)
    # the same text printed once without a star is a reported value; so is a value that is not a p-value
    plain = SimpleNamespace(resolve=lambda a: SimpleNamespace(content_excerpt=page_text + "; the difference had P = 0.05."))
    assert not significance_key(key, plain)
    assert not significance_key(rv("0.05", 0.05, P1), store) and not significance_key(key, None)


def test_a_test_that_drops_rows_by_a_threshold_is_rerun_without_it():
    # Herbicide-type paper: the printed rho reproduces on all rows, not after the code's own high-rate cut-off
    from reviewer.execution.run import threshold_alternatives

    base = dict(claim_id=1, operation="correlation", input_evidence=[CSV_ANCHOR], method_evidence=[P1],
                parameters={"x": "a", "y": "b", "method": "spearman"}, qualifier_policy="exclude_qualified")
    cut = SIRTestSpec(test_id="T003", population={"filters": [{"column": "rate", "op": "<", "value": 20000},
                                                              {"column": "arm", "op": "==", "value": "x"}]}, **base)
    group_only = SIRTestSpec(test_id="T004", population={"filters": [{"column": "arm", "op": "==", "value": "x"}]}, **base)
    alt = SIRTestSpec(test_id="T005", alternative_to="T003", population=cut.population, **base)
    out = threshold_alternatives([cut, group_only, alt])
    assert [t.test_id for t in out] == ["T8003"]
    v = out[0]
    assert v.alternative_to == "T003" and v.population["filters"] == [{"column": "arm", "op": "==", "value": "x"}]
    assert "without the exclusion threshold rate < 20000" in v.assumptions[0]


def test_a_summed_column_with_subtotal_rows_counts_each_unit_once(tmp_path, monkeypatch):
    # Cohen-type table: stages I, II, III, then 'I-III' per tumour type; a whole-column sum gave exactly 2 x 1005
    from reviewer.execution.executor import execute_spec
    from tests import synthetic_store

    rows = [("E2", 3), ("E3", 4), ("E2-E3", 7), ("E4", 5), ("E5", 6), ("E4-E5", 11)]
    header = "allele,cases_freq,cases_n,controls_freq,controls_n"
    monkeypatch.setattr(synthetic_store, "CSV_TEXT", "\n".join([header] + [f"{a},0.1,{n},0.1,200" for a, n in rows]) + "\n")
    store = synthetic_store.build_store(tmp_path)
    def spec(stat):
        return SIRTestSpec(test_id="T001", claim_id=1, operation="grouped_aggregate", input_evidence=[CSV_ANCHOR],
                           method_evidence=[P1], aggregation="overall", qualifier_policy="exclude_qualified",
                           parameters={"column": "cases_n", "statistic": stat})
    r = execute_spec(spec("sum"), store, PID)
    assert r.status == "ok" and r.computed_value == 18
    assert r.computed_metadata["subtotal_rows_excluded"] == [4, 7] and r.computed_metadata["sum_with_subtotals"] == 36
    assert execute_spec(spec("mean"), store, PID).computed_value == 4.5
    assert "subtotal_rows_excluded" not in execute_spec(spec("max"), store, PID).computed_metadata


def test_a_failed_value_the_claim_does_not_state_never_contradicts_it():
    # a claim about rejecting two hypotheses (a significance result) was marked Contradicted because two descriptive
    # means printed beside it, which the claim does not state, came out about 1% off
    from reviewer.adjudication.uncertainty import ClaimAssessment, _bounds, printed_in_claim
    from reviewer.compiler.claims import CompiledClaim
    from reviewer.execution.receipts import ReportedValue

    claim = CompiledClaim(claim_id=1, statement="We reject H1 and H2; 4.1% were reclassified (P=0.004) among 2,434 people.",
                          quote="reclassified 4.1% of participants", anchor="p:paper.pdf:p6", quote_verified=True, testable=True)
    rv = lambda text: ReportedValue(claim_id=1, text=text, value=1.0, anchor="p:paper.pdf:p6")  # noqa: E731
    assert printed_in_claim(rv("4.1%"), claim) and printed_in_claim(rv("P = 0.004"), claim)
    assert printed_in_claim(rv("2434"), claim) and printed_in_claim(rv("2 434"), claim)
    assert not printed_in_claim(rv("3.809"), claim) and not printed_in_claim(rv("4.10"), claim)
    assert not printed_in_claim(rv("1"), claim)  # the '1' of the label 'H1' is not the number 1
    a = ClaimAssessment(claim=claim, scope="raw_reproduction", allowed=(), default="Cannot be assessed")
    a.matches.append((rv("4.1%"), None))
    a.outside.append((rv("3.809"), None))
    assert _bounds(a) == (("Cannot be assessed", "Verified"), "Cannot be assessed")


def test_a_fraction_returned_by_a_test_declaring_percent_is_read_as_a_proportion():
    from reviewer.execution.comparator import compare_scalar
    from reviewer.execution.receipts import ReportedValue

    rv = ReportedValue(claim_id=1, text="4.1%", value=4.1, unit="percent", anchor="p:paper.pdf:p6")
    status, _, note = compare_scalar(0.04075, rv, "percent")
    assert status == "exact_match" and "proportion" in note
    assert compare_scalar(0.30, rv, "percent")[0] == "mismatch"  # a genuinely different number still fails


def test_a_failed_result_that_the_paper_prints_for_another_quantity_is_set_aside(tmp_path):
    # a data file labelled TD1..TD9 against the paper's TD1..TD10: the regression on the file's 'TD1' gave 0.6769, the
    # value the paper prints for TD2, and was compared with TD1's 0.527
    from reviewer.execution.comparator import ELSEWHERE, printed_elsewhere

    table = "Table 3. Adjusted R2. TD1 0.527 0.536 TD2 0.661 0.677 TD3 0.702 0.711"
    store = build_store(tmp_path, extra_pages={3: {"text": table, "page_class": "text"}})
    rv = ReportedValue(claim_id=1, text="0.527", value=0.527, anchor=f"{PID}:paper.pdf:p3")
    note = printed_elsewhere(0.6769, rv, "raw", store)
    assert note and note.startswith(ELSEWHERE) and "0.677" in note and "p3" in note
    assert printed_elsewhere(0.6201, rv, "raw", store) is None  # not printed anywhere: the mismatch stands
    assert printed_elsewhere(0.5268, rv, "raw", store) is None  # its own printed number never counts
    rv2 = ReportedValue(claim_id=1, text="0.53", value=0.53, anchor=f"{PID}:paper.pdf:p3")
    assert printed_elsewhere(0.6769, rv2, "raw", store) is None  # two significant digits could match by chance
    rv3 = ReportedValue(claim_id=1, text="527", value=527, anchor=f"{PID}:paper.pdf:p3")
    assert printed_elsewhere(661, rv3, "raw", store) is None  # integers never qualify


def test_bound_wording_and_no_could_not_run_entry_for_a_test_that_matched():
    from reviewer.adjudication.facts import phrase

    bound = ReportedValue(claim_id=1, text="<=2.6%", value=2.6, unit="percent", relation="<=", anchor=P1)
    exact = ReportedValue(claim_id=1, text="4.1%", value=4.1, unit="percent", anchor=P1)
    assert phrase("exact_match", bound) == "is within the printed bound"
    assert phrase("mismatch", bound) == "is outside the printed bound"
    assert phrase("exact_match", exact) == "matches the printed"


def test_a_group_named_in_prose_is_matched_to_the_one_data_label_it_names():
    from reviewer.execution.comparator import _pick_group

    rates = {"Breast": 0.33, "Colorectum": 0.65, "Esophagus": 0.69, "Ovary": 0.98, "Pancreas": 0.72, "Stomach": 0.70}
    assert _pick_group(rates, "ovarian cancers")[0] == 0.98
    assert _pick_group(rates, "colorectal cancer")[0] == 0.65 and _pick_group(rates, "pancreatic")[0] == 0.72
    assert _pick_group(rates, "ovarian and pancreatic cancers")[0] is None  # two groups named: no guess
    assert _pick_group(rates, "lung cancers")[0] is None
    arms = {"anonymous": 1.0, "mixed-anonymous": 2.0, "not-anonymous": 3.0}
    assert _pick_group(arms, "non-anonymous")[0] is None  # a negated name never reads as the plain group
    assert _pick_group({"HPV": 1.0, "non-HPV": 2.0}, "HPV-negative")[0] is None
    assert _pick_group({"Stage I": 1.0, "Stage II": 2.0}, "stage two cancers")[0] is None  # ambiguous stems


def test_a_relative_difference_gets_a_variant_against_the_other_reference():
    from reviewer.execution.run import denominator_alternatives

    spec = SIRTestSpec(test_id="T001", claim_id=1, operation="formula", input_evidence=[P1], method_evidence=[P1],
                       parameters={"expression": "((a-b)/b+(c - d) / d)/2*100",
                                   "variables": {k: {"literal": v, "anchor": P1} for k, v in zip("abcd", (30.7, 23.5, 60.3, 49.3))}})
    (alt,) = denominator_alternatives([spec])
    assert alt.test_id == "T7001" and alt.alternative_to == "T001"
    assert alt.parameters["expression"] == "((a-b)/a+(c-d)/c)/2*100"
    plain = spec.model_copy(update={"parameters": {**spec.parameters, "expression": "a/b*100"}})
    assert denominator_alternatives([plain]) == []


def test_an_uptake_printed_unsigned_matches_a_negative_change_of_the_same_size():
    from reviewer.execution.comparator import compare_bound
    from reviewer.execution.receipts import ExecutionReceipt

    def receipt(v):
        return ExecutionReceipt(run_id="R-T001", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                                status="ok", computed_value=v, computed_metadata={"scale": "raw"}, duration_ms=1)
    ctx = "per uatm of pCO2 the DIC uptake slope was 0.30 for one species and 0.05 for another"
    rv = lambda t, v: ReportedValue(claim_id=1, test_id="T001", text=t, value=v, anchor=P1)  # noqa: E731
    assert compare_bound(receipt(-0.3067), [rv("0.30", 0.30)], context=ctx)[0].match_status == "tolerance_match"
    assert compare_bound(receipt(-0.0599), [rv("0.05", 0.05)], context=ctx)[0].match_status == "tolerance_match"
    assert compare_bound(receipt(-0.45), [rv("0.30", 0.30)], context=ctx)[0].match_status == "mismatch"  # other size
    assert compare_bound(receipt(-0.3067), [rv("0.30", 0.30)], context="the slope was 0.30")[0].match_status == "mismatch"


def test_a_group_read_by_its_words_counts_only_when_a_sibling_confirms_the_reading():
    from reviewer.execution.comparator import GROUP_READ, compare_bound
    from reviewer.execution.receipts import ExecutionReceipt

    r = ExecutionReceipt(run_id="R-T001", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                         status="ok", computed_value={"1-Antofagasta": 0.1954, "2-Valdivia": 0.3654},
                         computed_metadata={"scale": "proportion"}, duration_ms=1)
    val = ReportedValue(claim_id=1, text="36.5%", value=36.5, unit="percent", group="Valdivia 50-54", anchor=P1)
    ant = ReportedValue(claim_id=1, text="21%", value=21, unit="percent", group="Antofagasta any atrophy", anchor=P1)
    both = compare_bound(r, [val, ant])
    assert [c.match_status for c in both] == ["exact_match", "mismatch"]  # the reading is confirmed: the failure counts
    (alone,) = compare_bound(r, [ant])
    assert alone.match_status == "unassessable" and alone.notes.startswith(GROUP_READ) and "21%" in alone.notes


def test_a_near_miss_is_a_miss_and_only_one_shared_factor_leaves_a_claim_unassessed():
    from reviewer.adjudication.uncertainty import ClaimAssessment, _bounds, _set_aside_raw_gaps
    from reviewer.compiler.claims import CompiledClaim
    from reviewer.execution.receipts import ComparisonResult

    claim = CompiledClaim(claim_id=1, statement="s", quote="q", anchor=P1, quote_verified=True, testable=True)
    spec = SIRTestSpec(test_id="T001", claim_id=1, operation="linear_regression", input_evidence=[P1], method_evidence=[P1],
                       parameters={"outcome": "y", "predictor": "x", "report": "coefficient"})
    summary = spec.model_copy(update={"test_id": "T002", "operation": "formula", "parameters": {"expression": "a/b"}})
    specs = {"T001": spec, "T002": summary}

    def pair(text, printed, got, tid="T001"):
        cmp = ComparisonResult(claim_id=1, test_id=tid, receipt_run_id="R-" + tid, reported_anchor=P1, reported_value=printed,
                               recomputed_value=got, delta=got - printed,
                               match_status="mismatch", notes="")
        return (ReportedValue(claim_id=1, test_id=tid, text=text, value=printed, anchor=P1), cmp)

    def assess(*pairs):
        a = ClaimAssessment(claim=claim, scope="raw_reproduction", allowed=(), default="Cannot be assessed")
        a.contradictions = list(pairs)
        _set_aside_raw_gaps(a, specs)
        return a

    assert len(assess(pair("0.1187", 0.1187, 0.1202)).contradictions) == 1  # 1.3% off: a near miss is a miss
    assert len(assess(pair("32", 32, 21)).contradictions) == 1
    omega = assess(pair("0.0031", 0.0031, 0.00199), pair("0.0005", 0.0005, 0.00033), pair("-0.00031", -0.00031, -0.0002))
    assert not omega.contradictions and len(omega.systematic) == 3  # one factor (~0.65) across all three
    assert _bounds(omega) == (("Cannot be assessed",), "Cannot be assessed")  # never Verified
    small = assess(pair("1.00", 1.0, 1.03), pair("2.00", 2.0, 2.06), pair("3.00", 3.0, 3.09))
    assert len(small.contradictions) == 3 and not small.systematic  # a shared factor near 1 is three near misses
    pvals = assess(pair("P = 0.010", 0.010, 0.0065), pair("P = 0.020", 0.020, 0.013), pair("P = 0.030", 0.030, 0.0195))
    assert len(pvals.contradictions) == 3  # p-values never share a factor
    mixed = assess(pair("0.0031", 0.0031, 0.00199), pair("0.0005", 0.0005, 0.0009), pair("-0.00031", -0.00031, -0.0002))
    assert len(mixed.contradictions) == 3 and not mixed.systematic



def test_tolerance_depends_on_the_quantity_not_on_one_percentage():
    from reviewer.execution.comparator import compare_scalar

    def status(text, value, computed, unit="raw", scale="raw", relation="="):
        rv = ReportedValue(claim_id=1, text=text, value=value, unit=unit, relation=relation, anchor=P1)
        return compare_scalar(computed, rv, scale)[0]
    assert status("P = 0.049", 0.049, 0.0504) == "mismatch"  # crosses 0.05: never close
    assert status("P = 0.05", 0.05, 0.058) == "mismatch"  # printed at the level, recomputed above it
    assert status("P = 0.03", 0.03, 0.038) == "tolerance_match"  # one printed unit off, same side of 0.05
    assert status("P = 0.049", 0.049, 0.0492) == "exact_match"
    assert status("2,434", 2434, 2410, unit="count", scale="count") == "mismatch"  # 24 observations missing
    assert status("2,434", 2434, 2434, unit="count", scale="count") == "exact_match"
    assert status("about 2,400", 2400, 2310, unit="count", scale="count") == "tolerance_match"  # the paper hedges
    assert status("0.1187", 0.1187, 0.1195) == "tolerance_match"  # a continuous estimate under 1% off
    assert status("0.1187", 0.1187, 0.1202) == "mismatch"


def test_a_failed_statistic_counts_only_when_the_paper_fixes_its_procedure():
    # Strittmatter type: Z = 2.44 printed, 5.07 under an independent-SE z test, but the paper computes Z only "as
    # outlined by Schellenberg et al.": methodological equivalence is not established, so no confirmed contradiction
    from reviewer.adjudication.uncertainty import ClaimAssessment, _assumed_procedures, _bounds, inferential
    from reviewer.compiler.claims import CompiledClaim
    from reviewer.execution.receipts import ComparisonResult, RecheckResult

    claim = CompiledClaim(claim_id=1, statement="s", quote="q", anchor=P1, quote_verified=True, testable=True)
    z = SIRTestSpec(test_id="T005", claim_id=1, operation="formula", input_evidence=[P1], method_evidence=[P1],
                    parameters={"expression": "(a-b)/sqrt(c**2+d**2)"})
    age = SIRTestSpec(test_id="T006", claim_id=1, operation="grouped_aggregate", input_evidence=[P1], method_evidence=[P1],
                      parameters={"column": "Age", "statistic": "min"})
    specs = {"T005": z, "T006": age}

    def pair(tid, text, printed, got):
        cmp = ComparisonResult(claim_id=1, test_id=tid, receipt_run_id="R-" + tid, reported_anchor=P1, reported_value=printed,
                               recomputed_value=got, delta=got - printed, match_status="mismatch", notes="")
        return (ReportedValue(claim_id=1, test_id=tid, text=text, value=printed, anchor=P1), cmp)

    def recheck(tid, procedure, quote=""):
        return RecheckResult(test_id=tid, claim_id=1, outcome="method_correct", original_run_id="R-" + tid,
                             procedure=procedure, procedure_quote=quote)

    zpair, agepair = pair("T005", "Z = 2.44", 2.44, 5.07), pair("T006", "32", 32, 21)
    assert inferential(z, zpair[0]) and not inferential(age, agepair[0])
    for procedure, assumed in (("cited_only", True), ("unstated", True), ("stated", False)):
        a = ClaimAssessment(claim=claim, scope="summary_arithmetic", allowed=(), default="Cannot be assessed")
        a.contradictions = [zpair]
        a.rechecks = [recheck("T005", procedure, "we applied the Z statistic as outlined by Schellenberg et al.")]
        _assumed_procedures(a, specs)
        assert bool(a.assumed) is assumed and bool(a.contradictions) is not assumed
        assert _bounds(a)[1] == ("Cannot be assessed" if assumed else "Contradicted")
    a = ClaimAssessment(claim=claim, scope="raw_reproduction", allowed=(), default="Cannot be assessed")
    a.contradictions = [agepair]
    a.rechecks = [recheck("T006", "unstated")]
    _assumed_procedures(a, specs)
    assert a.contradictions == [agepair] and _bounds(a)[1] == "Contradicted"  # a minimum is its own procedure


def test_the_recheck_procedure_is_held_to_a_verbatim_quote(monkeypatch):
    from reviewer.compiler import recheck as rc

    found = "we applied the Z statistic as outlined by Schellenberg et al."
    monkeypatch.setattr(rc, "locate_quote", lambda store, pid, q, hint=None: "p:paper.pdf:p2" if q == found else None)
    r = rc.Rechecker.__new__(rc.Rechecker)
    r.store, r.pid = None, "p"
    d = lambda kind, quote: rc.DraftRecheck(test_id="T005", procedure=kind, procedure_quote=quote)  # noqa: E731
    assert r.procedure(d("cited_only", found)) == {"procedure": "cited_only", "procedure_quote": found}
    assert r.procedure(d("stated", "a two-sided Welch t test was used"))["procedure"] == "unstated"  # not in the paper
    assert r.procedure(d("", ""))["procedure"] == "unstated"  # no answer is no evidence that the paper fixes it
    assert r.procedure(d("Cited only", found))["procedure"] == "cited_only"


def test_numbers_the_claim_prints_but_no_test_carries_are_unchecked_values():
    # seen live: 'Among 626 test-positive patients, cancer was localized ... in a median of 83% and ... 63%' was
    # Verified on the cohort count alone, because only 626 had been bound to a test
    from reviewer.adjudication.uncertainty import unbound_numbers
    from reviewer.compiler.claims import CompiledClaim

    claim = CompiledClaim(claim_id=5, statement="Among 626 test-positive patients, cancer was localized to two sites in a "
                          "median of 83% and to one organ in a median of 63% (IDH1, stage II, 2018 cohort).",
                          quote="q", anchor=P1, quote_verified=True, testable=True)
    bound = [ReportedValue(claim_id=5, text="626", value=626, anchor=P1)]
    out = unbound_numbers(claim, bound, set())
    assert [rv.text for rv in out] == ["83%", "63%"] and [rv.unit for rv in out] == ["percent", "percent"]
    assert unbound_numbers(claim, bound, {83.0, 63.0}) == []  # inputs of a matched check took part in it
    grouped = CompiledClaim(claim_id=1, statement="7 of 812 controls (2,434 people)", quote="q", anchor=P1,
                            quote_verified=True, testable=True)
    assert [rv.text for rv in unbound_numbers(grouped, [ReportedValue(claim_id=1, text="812", value=812, anchor=P1)],
                                              set())] == ["7", "2434"]


def _receipt(v, md=None, tid="T001"):
    from reviewer.execution.receipts import ExecutionReceipt
    return ExecutionReceipt(run_id=f"R-{tid}", test_id=tid, claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                            status="ok", computed_value=v, computed_metadata=md or {"scale": "raw"}, duration_ms=1)


def test_a_printed_p_value_never_compares_with_a_statistic():
    # seen live: coefficient / SE = -4.26 compared with the printed 'p=0.000' and reported as a contradiction
    from reviewer.execution.comparator import compare
    p = ReportedValue(claim_id=1, test_id="T001", text="p=0.000", value=0.0, anchor=P1)
    res = compare(_receipt(-4.2598), p)
    assert res.match_status == "unassessable" and "not comparable" in res.notes
    assert compare(_receipt(0.2), ReportedValue(claim_id=1, test_id="T001", text="p=0.005", value=0.005,
                                                anchor=P1)).match_status == "mismatch"  # a p-value still fails


def test_a_decrease_word_earlier_in_the_sentence_still_describes_the_number():
    # seen live: 'uptake' stood 81 characters before '0.30', one past the old window, and a -0.307 slope failed
    from reviewer.execution.comparator import compare_bound
    ctx = ("DIC uptake increased with pCO2 at species-specific rates, steepest for S. latissima (0.30 umol per uatm). "
           "Other values followed.")
    rv = ReportedValue(claim_id=1, test_id="T001", text="0.30", value=0.30, anchor=P1)
    assert compare_bound(_receipt(-0.3067), [rv], context=ctx)[0].match_status == "tolerance_match"
    # a decrease word in the previous sentence, further than 80 characters back, does not reach the number
    far = "Uptake was measured in every chamber over six hours of incubation in the dark. Later the slope was 0.30 per uatm."
    assert compare_bound(_receipt(-0.3067), [rv], context=far)[0].match_status == "mismatch"


def test_a_share_of_a_group_the_claim_names_is_compatible_not_contradicted():
    # seen live: '25% of the top 25 features' recomputed as 6 of all 127 listed features (4.7%) and called contradicted
    from reviewer.execution.comparator import compare_bound
    md = {"operation": "grouped_rate", "scale": "proportion", "pooled": {"k": 6, "n": 127, "rate": 6 / 127}}
    share = ReportedValue(claim_id=1, test_id="T001", text="25%", value=25.0, unit="percent", anchor=P1)
    ctx = "For SVM, only 25% of the top 25 features are consistently shown in the top 25 positions."
    res = compare_bound(_receipt(6 / 127, md), [share], context=ctx)[0]
    assert res.match_status == "compatible_under_assumption" and "6 of 25" in res.notes
    # no printed group size makes 6 events a quarter: the mismatch stands
    assert compare_bound(_receipt(6 / 127, md), [share], context="only 25% are selected in all 10 runs")[0].match_status == "mismatch"


def test_a_failed_value_whose_result_is_another_number_of_the_claim_is_a_binding_slip():
    # seen live: the mean of ten printed MSE values (0.00223) bound to the SD printed beside it, '0.0022 (0.0004)',
    # with the mean itself left unbound: the default verdict was Contradicted
    from reviewer.execution.comparator import compare_bound, is_ambiguous
    mean = ReportedValue(claim_id=1, text="0.0022", value=0.0022, anchor=P1)
    sd = ReportedValue(claim_id=1, test_id="T001", text="0.0004", value=0.0004, anchor=P1)
    res = compare_bound(_receipt(0.00223), [sd], claim_values=[mean, sd])[0]
    assert is_ambiguous(res) and "0.0022" in res.notes
    # a recomputed number that is none of the claim's printed numbers still fails
    assert compare_bound(_receipt(0.0031), [sd], claim_values=[mean, sd])[0].match_status == "mismatch"
    # nor does a one-digit number count (a coincidence is too likely)
    two = ReportedValue(claim_id=1, text="2", value=2.0, anchor=P1)
    seven = ReportedValue(claim_id=1, test_id="T001", text="7.0", value=7.0, anchor=P1)
    assert compare_bound(_receipt(2.2), [seven], claim_values=[two, seven])[0].match_status == "mismatch"


def test_a_mean_over_another_number_of_rows_than_the_printed_n_is_not_a_contradiction(tmp_path):
    # seen live: the mean over all 830 idea rows (3.208) graded against a table's 'Novelty 215 3.171' (one value per
    # participant) and reported as a contradiction
    from reviewer.execution.comparator import compare_bound, printed_sample_size
    page = ("Table 2. Summary statistics.\n n mean SD min max\n1 Idea quantity 215 3.809 2.265 0.000 10.000\n"
            "2 Novelty 215 3.171 1.025 1.000 6.286\n")
    store = build_store(tmp_path, extra_pages={3: {"text": page, "page_class": "text"}})
    p3 = f"{PID}:paper.pdf:p3"
    assert printed_sample_size(page, page.index("3.171")) == 215
    assert printed_sample_size("Mean age (n = 1,204) was 52.1 years.", 26) == 1204
    assert printed_sample_size("The mean was 3.2 in 2019.", 12) is None
    md = {"scale": "raw", "operation": "grouped_aggregate", "statistic": "mean", "aggregation": "overall", "n_used": 830}
    res = compare_bound(_receipt(3.208, md), [rv("3.171", 3.171, p3, test_id="T001")], store=store)[0]
    assert res.match_status == "unassessable" and "n = 215" in res.notes and "830 rows" in res.notes
    # the same sample size: the mismatch stands
    res = compare_bound(_receipt(3.208, {**md, "n_used": 215}), [rv("3.171", 3.171, p3, test_id="T001")], store=store)[0]
    assert res.match_status == "mismatch"
    # a minimum is not an average over the sample: left as compared
    res = compare_bound(_receipt(1.5, {**md, "statistic": "min"}), [rv("1.000", 1.0, p3, test_id="T001")], store=store)[0]
    assert res.match_status == "mismatch"


def test_numbers_written_in_scientific_notation_match_their_plain_spelling():
    # seen live: a CSV written by numpy.savetxt ('1.000000000000000000e+02'); every row selector 'MATURITY = 100'
    # matched no row, and all 16 tests of the paper were rejected
    from reviewer.execution.tables import norm_text
    assert norm_text("1.000000000000000000e+02") == norm_text(100.0) == norm_text("100") == norm_text(100) == "100"
    assert norm_text("2.303765648107995376e-02") == norm_text(0.023037656481079954)
    assert norm_text("0.50") == norm_text(0.5)
    # labels and other text are untouched
    assert [norm_text(x) for x in ("nan", "1,234", "E4", "Group A")] == ["nan", "1,234", "e4", "group a"]


def test_arithmetic_after_an_exclusion_on_inputs_printed_apart_is_not_held_against_the_claim():
    # seen live: 993 mutations of the 21 tumours left after excluding one sample, divided by the bases sequenced in
    # all 22 (printed in another table): 1.44 per Mb against the printed 1.51 (= 993 / (689 Mb x 21/22))
    from reviewer.adjudication.uncertainty import exclusion_mixes_sources
    from reviewer.compiler.claims import CompiledClaim

    def claim(text):
        return CompiledClaim(claim_id=1, statement=text, quote=text, anchor=P1, quote_verified=True, testable=True)

    def formula(*anchors):
        return SIRTestSpec(test_id="T001", claim_id=1, operation="formula", input_evidence=[P1], parameters={
            "expression": "a / b", "variables": {n: {"literal": 1.0, "anchor": a} for n, a in zip("ab", anchors)}})
    after = claim("After excluding the hypermutated sample, 993 mutations were found, 1.51 per Mb.")
    assert exclusion_mixes_sources(formula(P1, f"{PID}:paper.pdf:p3"), after)
    assert not exclusion_mixes_sources(formula(P1, P1), after)  # both inputs printed together: they describe one set
    assert not exclusion_mixes_sources(formula(P1, f"{PID}:paper.pdf:p3"), claim("993 mutations were found, 1.51 per Mb."))
    assert not exclusion_mixes_sources(formula(P1, f"{PID}:paper.pdf:p3"), claim("Including all samples, 993 mutations."))


def test_a_printed_p_value_is_compared_only_with_a_p_value():
    # seen live: 'P < 10^-96' bound to a test returning a median sensitivity (0.70): '0.70 < 1e-96' failed
    from reviewer.execution.comparator import compare
    p = ReportedValue(claim_id=1, text="P < 0.001", value=0.001, relation="<", anchor=P1)
    rate = _receipt(0.70, {"scale": "proportion", "operation": "grouped_rate", "report": "rate"})
    res = compare(rate, p)
    assert res.match_status == "unassessable" and "is a p-value" in res.notes and "rate" in res.notes
    assert compare(_receipt(0.70, {"scale": "raw", "operation": "grouped_aggregate"}), p).match_status == "unassessable"
    # a test that reports a p-value, a formula and a looked-up value are still compared
    assert compare(_receipt(0.0004, {"scale": "raw", "operation": "contingency_test", "report": "p_value"}), p).match_status == "exact_match"
    assert compare(_receipt(0.02, {"scale": "raw", "operation": "contingency_test", "report": "p_value"}), p).match_status == "mismatch"
    assert compare(_receipt(0.0004, {"scale": "raw", "operation": "formula"}), p).match_status == "exact_match"


def test_a_number_the_page_labels_as_a_p_value_is_not_compared_with_a_rate():
    # seen live: the page reads 'was 70% (P <\n10−96 one-sided', the compiler recorded only '10-96' (< 1e-96), and
    # the bound was graded against the median sensitivity 0.70
    from reviewer.execution.comparator import printed_pattern, _printed_as_p_value
    from reviewer.execution.receipts import ComparisonResult
    text = "the median sensitivity was 70% (P <\n10\u221296 one-sided)"
    assert printed_pattern("10-96").search(text)
    rv = ReportedValue(claim_id=1, text="10-96", value=1e-96, relation="<", anchor=P1)
    receipt = _receipt(0.70, {"scale": "proportion", "operation": "grouped_rate", "report": "rate"})
    res = ComparisonResult(test_id="T001", claim_id=1, receipt_run_id="R1", reported_value=1e-96, reported_anchor=P1,
                           recomputed_value=0.70, match_status="mismatch", delta=0.70, notes="bound check")

    class Store:
        def resolve(self, anchor):
            return type("A", (), {"content_excerpt": text})()
    results = [res]
    _printed_as_p_value(receipt, [rv], results, Store())
    assert results[0].match_status == "unassessable" and "as a p-value" in results[0].notes
    plain = [res]
    Store.resolve = lambda self, anchor: type("A", (), {"content_excerpt": "fewer than 10-96 cells"})()
    _printed_as_p_value(receipt, [rv], plain, Store())
    assert plain[0].match_status == "mismatch"


def test_columns_named_by_their_schema_label_or_without_a_footnote_mark_resolve():
    # seen live: 'B: Brenner gradient' (the label printed in the schema; five columns share the header) and
    # 'Mutation identified in tumor tissue' for a header printed with a footnote mark ('...tissue*')
    import pandas as pd
    from reviewer.execution.tables import Column, Table, TableError
    cols = [Column(0, "A", "", None, "c0"), Column(1, "B", "Brenner gradient", None, "c1"),
            Column(2, "C", "Brenner gradient", None, "c2"), Column(3, "D", "Mutation found\u2020", None, "c3")]
    t = Table("x", "csv", pd.DataFrame({c.key: [1] for c in cols}), cols, [2])
    assert t.resolve("C: Brenner gradient").letter == "C" and t.resolve("A: (blank header)").letter == "A"
    assert t.resolve("Mutation found").letter == "D" and t.resolve("D: Mutation found").letter == "D"
    for bad in ("Brenner gradient", "D: Brenner gradient", "Mutation"):  # ambiguous, wrong letter, partial name
        with pytest.raises(TableError):
            t.resolve(bad)


def test_a_column_total_that_misses_the_printed_total_is_a_coverage_gap_but_a_printed_sum_is_not():
    # seen live: a per-individual nuclei table listing 47 of the 48 individuals summed to 79,697 against 80,660
    from reviewer.adjudication.uncertainty import is_record_count_gap
    from reviewer.execution.receipts import ComparisonResult

    def cmp(status="mismatch"):
        return ComparisonResult(test_id="T001", claim_id=1, receipt_run_id="R1", reported_value=80660, reported_anchor=P1,
                                recomputed_value=79697, match_status=status, delta=-963)

    def spec(params):
        return {"T001": SIRTestSpec(test_id="T001", claim_id=1, operation="sum_check", input_evidence=[P1], parameters=params)}
    assert is_record_count_gap(cmp(), spec({"column": "total nuclei"}))
    assert not is_record_count_gap(cmp(), spec({"values": [{"literal": 1, "anchor": P1}]}))  # arithmetic on printed figures
    assert not is_record_count_gap(cmp("exact_match"), spec({"column": "total nuclei"}))


def test_matches_that_only_describe_the_sample_never_verify_a_stated_relationship():
    # seen live: only group sizes matched for 'X was associated with lower cognition in women but not men among 505
    # individuals', and only the smallest and largest aperture for 'the focal shift increases as the aperture falls'
    from reviewer.adjudication.uncertainty import only_describes_sample
    from reviewer.execution.receipts import ComparisonResult

    def pair(tid, text, unit, op, params, spec_unit=None):
        rv = ReportedValue(claim_id=1, text=text, value=float(text), unit=unit, relation="=", anchor=P1)
        cmp = ComparisonResult(test_id=tid, claim_id=1, receipt_run_id="R" + tid, reported_value=float(text),
                               reported_anchor=P1, recomputed_value=float(text), match_status="exact_match")
        return (rv, cmp), SIRTestSpec(test_id=tid, claim_id=1, operation=op, input_evidence=[P1], parameters=params, unit=spec_unit)

    sizes, s1 = pair("T001", "505", "count", "formula", {"expression": "a+b"}, "count")
    top, s2 = pair("T002", "1.49", "raw", "grouped_aggregate", {"column": "NA", "statistic": "max"})
    effect, s3 = pair("T003", "0.21", "raw", "correlation", {"x": "a", "y": "b"})
    specs = {"T001": s1, "T002": s2, "T003": s3}
    assert only_describes_sample("X was associated with lower cognition among 505 people", [sizes], specs)
    assert only_describes_sample("The shift increases as the aperture falls from 1.49", [top], specs)
    assert only_describes_sample("Values were higher in group A than in group B (range up to 1.49)", [top], specs)
    assert not only_describes_sample("X was associated with lower cognition", [sizes, effect], specs)  # the effect matched
    assert not only_describes_sample("There were 505 participants", [sizes], specs)  # no relationship stated
    # a comparison of counts can be carried by counts ('more deletions than amplifications')
    assert not only_describes_sample("147 amplifications, with more deletions than amplifications", [sizes], specs)


def test_range_endpoints_and_flattened_grids_do_not_produce_contradictions():
    # seen live: means of ten per-touchdown values bound to the ends of 'MSE = 0.0015–0.0028'; and a figure's
    # 'Ex In Ast Oli Opc Mic' over 12 numbers read row-wise (565/51) where it reads by column (565/191 gives 75%)
    from reviewer.execution.comparator import grid_numbers, is_range_endpoint
    text = "good agreement (R2 = 0.527\u20130.981, MSE = 0.0015\u20130.0028, MAE = 0.019 to 0.033)"
    assert is_range_endpoint(text, "0.0015") and is_range_endpoint(text, "0.0028") and is_range_endpoint(text, "0.033")
    assert not is_range_endpoint("the MSE was 0.0015 overall", "0.0015")
    assert not is_range_endpoint("was 70% (P <\n10\u221296 one-sided", "10-96")  # a power of ten, not a range
    grid = grid_numbers("Genes (n = 1,031) Ex In Ast Oli Opc Mic 565 51 32 71 18 13 191 3 37 102 10 22 Down Up")
    assert {565.0, 51.0, 191.0, 3.0} <= grid and 1031.0 not in grid
    assert not grid_numbers("Mean (SD) 0.0017 0.0022 0.0027 0.0034")  # a labelled table row is read as printed
    assert not grid_numbers("Arm A B C 1 2 3 4")  # not a whole number of rows under the labels


def test_a_formula_that_takes_the_printed_value_as_input_cannot_contradict_it():
    # seen live: 'study - ref' over Table 1 (0.16 - 0.14 = 0.02) was bound to the printed study frequency 0.16
    from reviewer.execution.comparator import compare_bound
    from reviewer.execution.receipts import ExecutionReceipt
    rv = ReportedValue(claim_id=1, text="0.16", value=0.16, unit="raw", relation="=", anchor=P1)
    r = ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64, status="ok",
                         duration_ms=1, computed_value=0.02,
                         computed_metadata={"operation": "formula", "scale": "raw", "expression": "study - ref",
                                            "inputs": {"study": 0.16, "ref": 0.14}}, input_anchors=[P1])
    out = compare_bound(r, [rv])
    assert out[0].match_status == "unassessable" and "as its input 'study'" in out[0].notes
    r2 = r.model_copy(update={"computed_metadata": {**r.computed_metadata, "inputs": {"study": 0.18, "ref": 0.16}}})
    assert compare_bound(r2, [rv])[0].match_status == "unassessable"  # 0.16 is the input 'ref'
    r3 = r.model_copy(update={"computed_metadata": {**r.computed_metadata, "inputs": {"a": 0.30, "b": 0.10}}})
    assert compare_bound(r3, [rv])[0].match_status == "mismatch"  # a genuine failure still counts


def test_a_value_inside_a_printed_range_matches_it():
    # seen live: NF1's 15% was compared with the first number of 'NF1, CDK4 and RB1 (12 to 15%)'
    from reviewer.execution.comparator import compare_bound
    from reviewer.execution.receipts import ExecutionReceipt
    rv = ReportedValue(claim_id=1, text="12 to 15%", value=12.0, unit="percent", relation="=", anchor=P1)

    def receipt(v):
        return ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                                status="ok", duration_ms=1, computed_value=v,
                                computed_metadata={"operation": "lookup_value", "scale": "percent"}, input_anchors=[P1])
    assert compare_bound(receipt(15.0), [rv])[0].match_status == "exact_match"
    assert compare_bound(receipt(13.2), [rv])[0].match_status == "exact_match"
    assert compare_bound(receipt(19.0), [rv])[0].match_status == "mismatch"  # outside the range still fails


def test_a_printed_range_across_groups_is_checked_against_the_smallest_and_largest_group():
    # seen live: 'sensitivity remained 69 to 98% for the five cancers' bound to per-cancer rates as made-up groups
    from reviewer.execution.comparator import compare_bound, range_end
    text = "sensitivity remained 69 to 98% for the five cancers without screening tests"
    assert range_end(text, "69") == "low" and range_end(text, "98%") == "high" and range_end(text, "five") is None

    class Store:
        def resolve(self, a):
            return type("A", (), {"content_excerpt": text})()
    from reviewer.execution.receipts import ExecutionReceipt
    rates = {"Esophagus": 0.689, "Liver": 0.95, "Ovary": 0.98, "Pancreas": 0.72, "Stomach": 0.70}
    r = ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                         status="ok", duration_ms=1, computed_value=rates,
                         computed_metadata={"operation": "grouped_rate", "scale": "proportion"}, input_anchors=[P1])
    lo = ReportedValue(claim_id=1, text="69", value=69.0, unit="percent", relation="=", anchor=P1, group="five lower")
    hi = ReportedValue(claim_id=1, text="98%", value=98.0, unit="percent", relation="=", anchor=P1, group="five upper")
    out = compare_bound(r, [lo, hi], store=Store())
    assert [o.match_status for o in out] == ["exact_match", "exact_match"]
    worse = r.model_copy(update={"computed_value": {**rates, "Ovary": 0.90}})
    assert compare_bound(worse, [lo, hi], store=Store())[1].match_status == "unassessable"  # never a contradiction


def test_a_coincidental_input_equal_to_a_mean_is_not_a_leak_but_a_difference_on_it_is():
    # seen live: the mean of ten per-touchdown MSE values is 0.0022 and the TD9 value is also printed as 0.0022
    from reviewer.compiler.validation import one_input_among_many
    from reviewer.execution.operators import FormulaParams
    ten = {f"m{i}": {"literal": 0.001 * i, "anchor": P1} for i in range(1, 11)}
    mean = FormulaParams.model_validate({"expression": "(" + "+".join(ten) + ")/10", "variables": ten})
    assert one_input_among_many(mean, "parameters.variables.m9.literal")
    diff = FormulaParams.model_validate({"expression": "a - b + 0*c", "variables": {k: {"literal": 1, "anchor": P1} for k in "abc"}})
    assert not one_input_among_many(diff, "parameters.variables.a.literal")  # moves one for one with the printed value
    two = FormulaParams.model_validate({"expression": "(a+b)/2", "variables": {k: {"literal": 1, "anchor": P1} for k in "ab"}})
    assert not one_input_among_many(two, "parameters.variables.a.literal")  # too few inputs to tell
    lo = FormulaParams.model_validate({"expression": "min(" + ",".join(ten) + ")", "variables": ten})
    assert one_input_among_many(lo, "parameters.variables.m1.literal")  # a printed range end checked against a table


def test_a_near_miss_category_label_takes_the_datas_spelling_but_never_flips_a_group():
    # seen live: every coverage test used the paper's 'mixed-anonymity' where the data says 'mixed-anonymous'
    from reviewer.compiler.methodology import near_label, relabel
    present = ["mixed-anonymous", "anonymous", "non-anonymous"]
    assert near_label("mixed-anonymity", present) == "mixed-anonymous"
    assert near_label("non-anonymous", ["anonymous", "mixed"]) is None  # contained in the other: a different group
    assert near_label("Stage II", ["Stage III", "Stage I"]) is None
    assert near_label("mixed-anonymity", ["anonymous", "selektively-anonymous"]) is None  # nothing close
    raw = {"test_id": "T101", "parameters": {"reference": {"Cond": "mixed-anonymity"}}, "description": "vs mixed-anonymity"}
    err = ("parameters.reference['Cond']: value(s) ['mixed-anonymity'] never occur in column 'Cond'; values present "
           "include ['mixed-anonymous', 'anonymous', 'non-anonymous']")
    fixed, changes = relabel(raw, [err])
    assert fixed["parameters"]["reference"]["Cond"] == "mixed-anonymous" and fixed["description"] == "vs mixed-anonymity"
    assert changes == {"mixed-anonymity": "mixed-anonymous"}
    assert relabel(raw, [err, "parameters.column: no such column"]) is None  # another error: left to the repair round


def test_a_printed_group_label_is_not_a_measured_value():
    # seen live: '28 had P = 2.1' (P is a category, counted per group) was compared with a recomputed mean P of 2.33
    from reviewer.execution.comparator import compare_bound
    from reviewer.execution.receipts import ExecutionReceipt
    label = ReportedValue(claim_id=1, text="2.1", value=2.1, unit="raw", relation="=", anchor=P1)
    count = ReportedValue(claim_id=1, text="28", value=28.0, unit="count", relation="=", anchor=P1, group="P = 2.1")
    other = ReportedValue(claim_id=1, text="24", value=24.0, unit="count", relation="=", anchor=P1, group="P = 12.1")
    r = ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                         status="ok", duration_ms=1, computed_value=2.331,
                         computed_metadata={"operation": "grouped_aggregate", "scale": "raw"}, input_anchors=[P1])
    assert compare_bound(r, [label], claim_values=[label, count])[0].match_status == "unassessable"
    assert compare_bound(r, [label], claim_values=[label, other])[0].match_status == "mismatch"  # 12.1 is not 2.1


def test_values_crowded_onto_a_single_number_test_are_unbound_for_coverage():
    # seen live: one regression test bound to two coefficients and their two p-values, so all four were void
    from reviewer.compiler.methodology import unbind_crowded
    t = SIRTestSpec(test_id="T001", claim_id=1, operation="linear_regression", input_evidence=[P1],
                    parameters={"outcome": "y", "predictor": "x"})
    g = SIRTestSpec(test_id="T002", claim_id=1, operation="cohort_count", input_evidence=[P1], group_by=["arm"])
    vals = [ReportedValue(claim_id=1, test_id="T001", text=x, value=float(x), unit="raw", relation="=", anchor=P1)
            for x in ("0.355", "0.431")]
    vals += [ReportedValue(claim_id=1, test_id="T002", text=x, value=float(x), unit="count", relation="=", anchor=P1,
                           group=gr) for x, gr in (("10", "A"), ("12", "B"))]
    warnings = []
    former = unbind_crowded([t, g], vals, warnings)
    assert former == {0: "T001", 1: "T001"} and [v.test_id for v in vals] == [None, None, "T002", "T002"]
    assert warnings and "unbound for the coverage round" in warnings[0]
    same = [v.model_copy(update={"test_id": "T001", "text": "0.5", "value": 0.5}) for v in vals[:2]]
    assert unbind_crowded([t], same, []) == {}  # the same number printed twice is fine


def test_a_rate_over_the_ids_an_events_table_lists_is_not_a_finding_unless_its_denominator_is_printed():
    # seen live: 'TP53 pathway altered in 64% of tumors' against 13/23, where 23 counts the samples an alteration table
    # lists (samples with no alteration are absent) and the paper speaks of 22 samples
    from reviewer.execution.comparator import compare_bound
    from reviewer.execution.receipts import ExecutionReceipt

    class Store:
        def __init__(self, text):
            self.text = text

        def resolve(self, a):
            return type("A", (), {"content_excerpt": self.text})()
    rv = ReportedValue(claim_id=1, text="64%", value=64.0, unit="percent", relation="=", anchor=P1)
    md = {"operation": "grouped_rate", "scale": "proportion", "aggregation": "pooled", "distinct": "Sample",
          "denominator_given": False, "pooled": {"k": 13, "n": 23, "rate": 13 / 23}}
    r = ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                         status="ok", duration_ms=1, computed_value=13 / 23, computed_metadata=md, input_anchors=[P1])
    assert compare_bound(r, [rv], store=Store("pathway altered in 64% of tumors"))[0].match_status == "unassessable"
    assert compare_bound(r, [rv], store=Store("of the 23 tumors, 64% had a TP53 pathway alteration"))[0].match_status == "mismatch"
    given = r.model_copy(update={"computed_metadata": {**md, "denominator_given": True}})
    assert compare_bound(given, [rv], store=Store("altered in 64% of tumors"))[0].match_status == "mismatch"


def test_unit_prefix_slips_and_nominal_round_sizes_are_not_findings():
    # seen live: alpha computed in nm (596.9) for a printed 0.6, and '200 nm' / '50 nm' beads measured as 210 / 48 nm
    from reviewer.execution.comparator import compare_bound, round_figure_half
    from reviewer.execution.receipts import ExecutionReceipt

    def receipt(v):
        return ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                                status="ok", duration_ms=1, computed_value=v,
                                computed_metadata={"operation": "formula", "scale": "raw"}, input_anchors=[P1])

    def rv(text, value, unit="raw"):
        return ReportedValue(claim_id=1, text=text, value=value, unit=unit, relation="=", anchor=P1)
    assert compare_bound(receipt(596.9), [rv("0.6", 0.6)])[0].match_status == "unassessable"
    assert compare_bound(receipt(0.9), [rv("0.6", 0.6)])[0].match_status == "mismatch"
    assert compare_bound(receipt(210.0), [rv("200 nm", 200.0)])[0].match_status == "unassessable"
    assert compare_bound(receipt(48.0), [rv("50 nm", 50.0)])[0].match_status == "unassessable"
    assert compare_bound(receipt(260.0), [rv("200 nm", 200.0)])[0].match_status == "mismatch"  # beyond the rounding
    assert compare_bound(receipt(36.0), [rv("40%", 40.0, "percent")])[0].match_status == "mismatch"  # percents are exact
    assert compare_bound(receipt(210.0), [rv("200", 200.0, "count")])[0].match_status == "mismatch"  # counts are exact
    assert round_figure_half("1,500 mg") == 50 and round_figure_half("136 nm") is None


def test_a_weighted_mean_under_other_weights_is_not_a_finding():
    # seen live: accuracy as (r1*n1 + r2*n2)/N with 72/72 class sizes, where the paper has 144/72; the printed 95.4%
    # lies between the recalls 100 and 86.1, so it is the same mean under other weights
    from reviewer.execution.comparator import averaged_inputs, compare_bound
    from reviewer.execution.receipts import ExecutionReceipt
    expr = "(R_g * n_g + R_h * n_h) / N"
    inputs = {"R_g": 100.0, "R_h": 86.1, "n_g": 72, "n_h": 72, "N": 144}
    assert sorted(averaged_inputs(expr, inputs)) == ["R_g", "R_h"]
    assert averaged_inputs("(a + b + c) / 3", {"a": 1.0, "b": 2.0, "c": 4.0}) is None  # nothing weights them
    assert averaged_inputs("a - b + c", {"a": 1.0, "b": 2.0, "c": 4.0}) is None

    def receipt(expression, ins, v):
        return ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                                status="ok", duration_ms=1, computed_value=v, input_anchors=[P1],
                                computed_metadata={"operation": "formula", "scale": "percent", "expression": expression, "inputs": ins})

    def rv(text, value):
        return ReportedValue(claim_id=1, text=text, value=value, unit="percent", relation="=", anchor=P1)
    assert compare_bound(receipt(expr, inputs, 93.05), [rv("95.4%", 95.4)])[0].match_status == "unassessable"
    assert compare_bound(receipt(expr, inputs, 93.05), [rv("80.0%", 80.0)])[0].match_status == "mismatch"  # outside the inputs
    assert compare_bound(receipt("(a + b) / 2 + c", {"a": 10.0, "b": 20.0, "c": 0.0}, 15.0), [rv("17%", 17.0)])[0].match_status == "mismatch"


def test_a_cut_off_reply_is_asked_for_once_more_shorter():
    # seen live: one compile reply ran to 218,000 characters and hit the output limit, which left the paper unreviewed
    import pytest
    from pydantic import BaseModel

    from reviewer.llm import ReplyCutOff, complete_json

    class Out(BaseModel):
        n: int

    class Fake:
        def __init__(self, replies):
            self.replies, self.calls = list(replies), []

        def complete(self, system, user, *, purpose, **_):
            self.calls.append((purpose, user))
            r = self.replies.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
    fake = Fake([ReplyCutOff("cut off"), '{"n": 3}'])
    assert complete_json(fake, "s", "u", Out, purpose="compile", on_cutoff="SHORTER").n == 3
    assert fake.calls[1][0] == "compile:brief" and fake.calls[1][1].endswith("SHORTER")
    fake = Fake([ReplyCutOff("cut off"), "not json", '{"n": 4}'])  # the shorter ask leaves the JSON retry intact
    assert complete_json(fake, "s", "u", Out, purpose="compile", on_cutoff="SHORTER").n == 4
    with pytest.raises(ReplyCutOff):
        complete_json(Fake([ReplyCutOff("a"), ReplyCutOff("b")]), "s", "u", Out, purpose="compile", on_cutoff="SHORTER")
    with pytest.raises(ReplyCutOff):  # without a note, a cut-off reply is not retried
        complete_json(Fake([ReplyCutOff("a")]), "s", "u", Out, purpose="compile")


def test_a_test_that_says_it_departs_from_the_papers_method_confirms_no_contradiction():
    # seen live: an OLS fit on idea-level rows 'rather than run on one row per participant as in the paper', without
    # the authors' covariate, gave -0.623 for a printed beta of -0.541
    from reviewer.execution.comparator import compare_bound, declared_departure
    from reviewer.execution.receipts import ExecutionReceipt
    said = ["the regression is weighted by ideas per participant rather than run on one row per participant as in the "
            "paper; the sample covariate used by the authors is not identifiable in the file"]
    assert declared_departure(said) and declared_departure(["the covariate used by the authors is not available"])
    assert declared_departure(["percentages use the final sample rather than the initial one, as in the paper"]) is None
    assert declared_departure(["this differs from the paper only in rounding"]) is None
    r = ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                         status="ok", duration_ms=1, computed_value=-0.623, input_anchors=[P1],
                         computed_metadata={"operation": "linear_regression", "scale": "raw"})
    rv = ReportedValue(claim_id=1, text="-0.541", value=-0.541, unit="raw", relation="=", anchor=P1)
    assert compare_bound(r, [rv], assumptions=said)[0].match_status == "unassessable"
    assert compare_bound(r, [rv])[0].match_status == "mismatch"
    ok = rv.model_copy(update={"text": "-0.623", "value": -0.623})
    assert compare_bound(r, [ok], assumptions=said)[0].match_status == "exact_match"  # a match still counts


def test_a_rate_reproduced_on_complete_cases_is_compatible_not_contradicted():
    # seen live: atrophy defined on pepsinogen columns blank in most rows; counting blanks as non-events gave 10/66
    # (15.15%) for a printed 15.4%, which is 10/65 once rows with no measurement leave the denominator
    import pandas as pd

    from reviewer.execution.comparator import compare_bound
    from reviewer.execution.operators import GroupedRateParams, op_grouped_rate
    from reviewer.execution.receipts import ExecutionReceipt

    class Table:
        def __init__(self, df):
            self.df = df

        def series(self, c):
            return self.df[c]

    class Ctx:
        def __init__(self, df, spec):
            self._t, self.spec = Table(df), spec

        def table(self, *_):
            return self._t

        def population(self, t):
            return (t.df["site"] == "A").to_numpy()

        def mask(self, t, filters):
            v = pd.to_numeric(t.df["pg"], errors="coerce")
            return (v <= 70).fillna(False).to_numpy()

        def groups(self, *_):
            return []
    df = pd.DataFrame({"site": ["A"] * 66, "pg": ["50"] * 10 + ["90"] * 55 + [""]})
    spec = type("S", (), {"aggregation": "", "group_by": []})()
    p = GroupedRateParams.model_validate({"event": [{"column": "pg", "op": "<=", "value": 70}]})
    res = op_grouped_rate(Ctx(df, spec), p)
    assert res.metadata["pooled"]["n"] == 66 and res.metadata["pooled_complete_cases"] == {"k": 10, "n": 65, "rate": 10 / 65}
    r = ExecutionReceipt(run_id="R1", test_id="T001", claim_id=1, lane="builtin_operator", code_hash="0" * 64,
                         status="ok", duration_ms=1, computed_value=10 / 66, input_anchors=[P1],
                         computed_metadata={"operation": "grouped_rate", "scale": "proportion", **res.metadata})
    printed = ReportedValue(claim_id=1, text="15.4%", value=15.4, unit="percent", relation="=", anchor=P1)
    assert compare_bound(r, [printed])[0].match_status == "compatible_under_assumption"
    other = printed.model_copy(update={"text": "25.0%", "value": 25.0})
    assert compare_bound(r, [other])[0].match_status == "mismatch"  # neither reading reproduces it


def test_a_number_folded_into_the_paraphrase_from_another_page_is_not_the_claims_own():
    from reviewer.adjudication.uncertainty import printed_in_claim
    from reviewer.compiler.claims import CompiledClaim
    from reviewer.execution.receipts import ReportedValue

    claim = CompiledClaim(claim_id=4, statement="Sub-clustering gave 13, 12, 4, 5, 3 and 4 subpopulations, summarised in "
                          "the Discussion as 40 distinct subpopulations.", quote="resulting in 13 Ex, 12 In, 4 Ast, 5 Oli, "
                          "3 Opc and 4 Mic sub-clusters", anchor="p:paper.pdf:p3", quote_verified=True, testable=True)
    on = lambda text, page: ReportedValue(claim_id=4, text=text, value=1.0, anchor=f"p:paper.pdf:p{page}")  # noqa: E731
    assert not printed_in_claim(on("40 distinct subpopulations", 5), claim)  # the Discussion's number, page 5
    assert printed_in_claim(on("13", 5), claim) and printed_in_claim(on("40", 3), claim)


def test_matches_beside_a_claim_never_verify_its_stated_result():
    # seen live: only the mean and SD of the MSE values matched for 'the MSE rose to a maximum at TD6 and then fell'
    from reviewer.adjudication.uncertainty import only_context
    from reviewer.compiler.claims import CompiledClaim
    from reviewer.execution.receipts import ComparisonResult

    def pair(tid, text, op, params):
        rv = ReportedValue(claim_id=1, text=text, value=float(text), unit="raw", relation="=", anchor=P1)
        cmp = ComparisonResult(test_id=tid, claim_id=1, receipt_run_id="R" + tid, reported_value=float(text),
                               reported_anchor=P1, recomputed_value=float(text), match_status="exact_match")
        return (rv, cmp), SIRTestSpec(test_id=tid, claim_id=1, operation=op, input_evidence=[P1], parameters=params)

    claim = lambda statement, quote="": CompiledClaim(claim_id=1, statement=statement, quote=quote, anchor=P1,  # noqa: E731
                                                      quote_verified=bool(quote), testable=True)
    mean, s1 = pair("T001", "0.1546", "grouped_aggregate", {"column": "MSE", "statistic": "mean"})
    rate, s2 = pair("T002", "0.21", "formula", {"expression": "a/b", "a": {"literal": 21, "anchor": P1}})
    corr, s3 = pair("T003", "0.44", "correlation", {"x": "a", "y": "b"})
    specs = {"T001": s1, "T002": s2, "T003": s3}
    assert only_context(claim("The MSE rose to a maximum at TD6 and then fell towards TD10"), [mean], specs)
    assert not only_context(claim("The MSE rose to a maximum of 0.1546 at TD6"), [mean], specs)  # the claim states it
    assert not only_context(claim("Rates rose in 21 of 100 sites"), [rate], specs)  # fed by a number the claim states
    assert not only_context(claim("Yield rose steadily with rainfall"), [corr], specs)  # a check of the trend
    assert not only_context(claim("The mean MSE was reported"), [mean], specs)  # no trend stated
    # a comparison whose two sides matched is carried by them, even when the statement prints no digits
    assert not only_context(claim("The mean MSE was lower for the new model than for the old one"), [mean], specs)
    assert not only_context(claim("The MSE rose at TD6", quote="MSE peaked (0.1546) at TD6"), [mean], specs)
