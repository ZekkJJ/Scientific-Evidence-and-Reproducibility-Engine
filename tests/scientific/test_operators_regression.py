"""Milestone 3 regression on the starter collection: hand-written SIR tests through the real operators.

Expected numbers were computed from the cached data before these tests were written (Cohen
Table S5, Mathys Supplementary Table 2, Strittmatter p3, Parsons Table 2) and are test oracles
only; production code never sees them.
"""

from __future__ import annotations

import pytest

from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.models import pdf_anchor_id, sheet_anchor_id
from reviewer.execution.comparator import compare
from reviewer.execution.executor import execute_spec
from reviewer.execution.receipts import ReportedColumn, ReportedValue
from tests.conftest import find_paper

pytestmark = [pytest.mark.starter, pytest.mark.slow]

COHEN_XLSX = "data/supplementary_tables_S1_to_S11.xlsx"
MATHYS_XLSX = "data/supplementary_table_02.xlsx"


def _spec(test_id: str, **kw) -> SIRTestSpec:
    return SIRTestSpec(test_id=test_id, claim_id=kw.pop("claim_id", 1), **kw)


def _rv(text: str, value: float, anchor: str, unit: str = "raw", **kw) -> ReportedValue:
    return ReportedValue(claim_id=kw.pop("claim_id", 1), text=text, value=value, unit=unit, anchor=anchor, **kw)


# ---------------------------------------------------------------- Cohen: estimator choice


@pytest.fixture(scope="module")
def cohen(starter_root):
    return find_paper(starter_root, "Cohen").name


def _stage_rate(cohen: str, stage: str, aggregation: str, test_id: str) -> SIRTestSpec:
    return _spec(
        test_id,
        operation="grouped_rate",
        input_evidence=[sheet_anchor_id(cohen, COHEN_XLSX, "Table S5")],
        method_evidence=[pdf_anchor_id(cohen, "paper.pdf", 3)],
        population={"filters": [{"column": "Tumor type", "op": "!=", "value": "Normal"},
                                {"column": "AJCC Stage", "op": "==", "value": stage}]},
        group_by=["Tumor type"],
        aggregation=aggregation,
        parameters={"event": [{"column": "CancerSEEK Test Result", "op": "==", "value": "Positive"}]},
    )


@pytest.mark.parametrize("stage,printed,median,pooled_k,pooled_n", [
    ("I", 43, 0.431677, 95, 199),
    ("II", 73, 0.728726, 314, 497),
    ("III", 78, 0.782732, 217, 309),
])
def test_cohen_stage_sensitivity_median_not_pooled(starter_run, cohen, stage, printed, median, pooled_k, pooled_n):
    store = starter_run.store
    med = execute_spec(_stage_rate(cohen, stage, "median_of_groups", "T001"), store, cohen)
    pool = execute_spec(_stage_rate(cohen, stage, "pooled", "T002"), store, cohen)
    assert med.status == "ok" and pool.status == "ok", (med.stderr, pool.stderr)
    assert med.computed_value == pytest.approx(median, abs=1e-6)
    assert med.computed_metadata["n_groups"] == 8
    assert (pool.computed_metadata["pooled"]["k"], pool.computed_metadata["pooled"]["n"]) == (pooled_k, pooled_n)

    reported = _rv(f"{printed}%", printed, pdf_anchor_id(cohen, "paper.pdf", 3), "percent")
    assert compare(med, reported).match_status == "exact_match"
    assert compare(pool, reported).match_status == "mismatch"
    alt = compare(pool, reported, alternatives=[(med, "median of per-cancer-type sensitivities")])
    assert alt.match_status == "compatible_under_assumption"


def test_cohen_overall_sensitivity_and_specificity(starter_run, cohen):
    store = starter_run.store
    s5 = sheet_anchor_id(cohen, COHEN_XLSX, "Table S5")
    p1 = pdf_anchor_id(cohen, "paper.pdf", 1)
    event = {"event": [{"column": "CancerSEEK Test Result", "op": "==", "value": "Positive"}]}
    pooled = execute_spec(_spec("T003", operation="grouped_rate", input_evidence=[s5], method_evidence=[p1],
                                population={"filters": [{"column": "Tumor type", "op": "!=", "value": "Normal"}]},
                                aggregation="pooled", parameters=event), store, cohen)
    assert pooled.computed_value == pytest.approx(626 / 1005)
    assert compare(pooled, _rv("62%", 62, p1, "percent")).match_status == "exact_match"
    fp = execute_spec(_spec("T004", operation="grouped_rate", input_evidence=[s5], method_evidence=[p1],
                            population={"filters": [{"column": "Tumor type", "op": "==", "value": "Normal"}]},
                            aggregation="pooled", parameters=event), store, cohen)
    assert (fp.computed_metadata["pooled"]["k"], fp.computed_metadata["pooled"]["n"]) == (7, 812)
    spec = execute_spec(_spec("T005", operation="formula", input_evidence=[s5], method_evidence=[p1],
                              parameters={"expression": "1 - k/n", "variables": {
                                  "k": {"literal": 7, "anchor": p1}, "n": {"literal": 812, "anchor": p1}}, "scale": "proportion"}), store, cohen)
    assert compare(spec, _rv(">99%", 99, p1, "percent", relation=">")).match_status == "exact_match"
    spec_pct = execute_spec(_spec("T006", operation="formula", input_evidence=[s5], method_evidence=[p1],
                                  parameters={"expression": "100 * (1 - k/n)", "variables": {
                                      "k": {"literal": 7, "anchor": p1}, "n": {"literal": 812, "anchor": p1}}}), store, cohen)
    assert compare(spec_pct, _rv(">99%", 99, p1, "percent", relation=">")).match_status == "exact_match"


def test_cohen_qualifier_policy_is_explicit_and_counted(starter_run, cohen):
    store = starter_run.store
    s6 = sheet_anchor_id(cohen, COHEN_XLSX, "Table S6")
    base = dict(operation="grouped_aggregate", input_evidence=[s6], method_evidence=[pdf_anchor_id(cohen, "paper.pdf", 2)],
                population={"filters": [{"column": "Tumor type", "op": "==", "value": "Normal"}]}, aggregation="overall",
                parameters={"column": "AFP (pg/ml)", "statistic": "median"})
    excl = execute_spec(_spec("T001", qualifier_policy="exclude_qualified", **base), store, cohen)
    limit = execute_spec(_spec("T002", qualifier_policy="use_reported_limit", **base), store, cohen)
    strict = execute_spec(_spec("T003", qualifier_policy="fail_on_qualified", **base), store, cohen)
    missing = execute_spec(_spec("T004", **base), store, cohen)
    assert excl.status == limit.status == "ok"
    counts = excl.computed_metadata["qualifier_counts"]
    afp = next(v for k, v in counts.items() if "AFP" in k)
    assert afp.get("below_detection_limit", 0) > 0
    assert excl.computed_metadata["n_used"] < limit.computed_metadata["n_used"]
    assert excl.computed_metadata["qualifier_policy"] == "exclude_qualified"
    assert strict.status == "missing_data" and "fail_on_qualified" in strict.stderr
    assert missing.status == "missing_data" and "qualifier_policy" in missing.stderr


# ---------------------------------------------------------------- Mathys: column relationship and direction


def test_mathys_ex_fold_change_is_log2_late_over_early(starter_run, starter_root):
    mathys = find_paper(starter_root, "Mathys").name
    store = starter_run.store
    ex = sheet_anchor_id(mathys, MATHYS_XLSX, "Ex")
    method = [pdf_anchor_id(mathys, "supplements/author_correction.pdf", 1)]
    common = dict(operation="log2_fold_change", input_evidence=[ex], method_evidence=method, qualifier_policy="exclude_qualified")
    fwd = execute_spec(_spec("T001", parameters={"numerator": "Y", "denominator": "Z", "key_column": "W"}, **common), store, mathys)
    rev = execute_spec(_spec("T002", parameters={"numerator": "Z", "denominator": "Y"}, **common), store, mathys)
    assert fwd.status == "ok", fwd.stderr
    reported = ReportedValue(claim_id=1, text="IndModel.FC", anchor=ex, column=ReportedColumn(table=ex, column="AA"))
    res = compare(fwd, reported, store=store)
    assert res.match_status == "exact_match", res.notes
    assert res.recomputed_value["n_rows_compared"] > 16000
    assert compare(rev, reported, store=store).match_status == "direction_reversed"
    one = execute_spec(_spec("T003", parameters={"numerator": "Y", "denominator": "Z", "select": {"column": "W", "equals": "DYNLL1"}}, **common),
                       store, mathys)
    assert one.computed_value == pytest.approx(0.946628, abs=1e-6)  # W3 = DYNLL1, AA3 = 0.946627568
    assert one.computed_metadata["row_number"] == 3
    # the sheet holds three side-by-side blocks: column A labels block 1, so row 17 is DYNLL1 there but not in block 3
    wrong = execute_spec(_spec("T004", parameters={"numerator": "Y", "denominator": "Z", "select": {"column": "A", "equals": "DYNLL1"}}, **common),
                         store, mathys)
    assert wrong.computed_metadata["row_number"] == 17 and wrong.computed_value != pytest.approx(0.946628, abs=1e-3)


# ---------------------------------------------------------------- Strittmatter: binomial SEs from cited numbers


def test_strittmatter_binomial_standard_errors(starter_run, starter_root):
    stritt = find_paper(starter_root, "Strittmatter").name
    store = starter_run.store
    p3 = pdf_anchor_id(stritt, "paper.pdf", 3)
    csv = f"{stritt}:data/table_1_allele_frequencies.csv"

    def se(test_id, p, n_people):
        return execute_spec(_spec(test_id, operation="formula", input_evidence=[p3], method_evidence=[p3], parameters={
            "expression": "sqrt(p * (1 - p) / (2 * n))",
            "variables": {"p": {"literal": p, "anchor": p3}, "n": {"literal": n_people, "anchor": p3}}}), store, stritt)

    patients, controls = se("T001", 0.50, 30), se("T002", 0.16, 91)
    assert patients.computed_value == pytest.approx(0.0645, abs=5e-5)
    assert controls.computed_value == pytest.approx(0.0272, abs=5e-5)
    assert compare(patients, _rv("± 0.06", 0.06, p3)).match_status == "exact_match"
    assert compare(controls, _rv("± 0.03", 0.03, p3)).match_status == "exact_match"
    # same SE from the supplied CSV: frequency and chromosome count looked up by allele
    from_csv = execute_spec(_spec("T003", operation="binomial_se", input_evidence=[csv], method_evidence=[p3], parameters={
        "p": {"anchor": csv, "column": "study_controls_frequency", "row": {"column": "allele", "equals": "E4"}},
        "n": {"anchor": csv, "column": "study_controls_chromosomes", "row": {"column": "allele", "equals": "E4"}}}), store, stritt)
    assert from_csv.status == "ok", from_csv.stderr
    assert compare(from_csv, _rv("± 0.03", 0.03, p3)).match_status == "exact_match"
    assert csv in from_csv.input_anchors


# ---------------------------------------------------------------- Parsons: unrounded summary arithmetic


def test_parsons_any_alteration_uses_unrounded_rates(starter_run, starter_root):
    parsons = find_paper(starter_root, "Parsons").name
    store = starter_run.store
    p9 = pdf_anchor_id(parsons, "paper.pdf", 9)

    def lit(v):
        return {"literal": v, "anchor": p9}

    unrounded = execute_spec(_spec("T001", operation="formula", input_evidence=[p9], method_evidence=[p9], parameters={
        "expression": "100 * (a / b + c / d)", "variables": {"a": lit(27), "b": lit(105), "c": lit(1), "d": lit(22)}}), store, parsons)
    rounded = execute_spec(_spec("T002", operation="formula", input_evidence=[p9], method_evidence=[p9], parameters={
        "expression": "x + y", "variables": {"x": lit(26), "y": lit(5)}}), store, parsons)
    reported = _rv("30%", 30, p9, "percent")
    assert unrounded.computed_value == pytest.approx(30.26, abs=0.01)
    assert compare(unrounded, reported).match_status == "exact_match"
    # 31 does not round to 30: the table sums unrounded rates (one unit off is reported as tolerance_match, not exact)
    assert compare(rounded, reported).match_status == "tolerance_match"


def test_parsons_idh1_denominators(starter_run, starter_root):
    parsons = find_paper(starter_root, "Parsons").name
    store = starter_run.store
    p1, p4 = pdf_anchor_id(parsons, "paper.pdf", 1), pdf_anchor_id(parsons, "paper.pdf", 4)
    total = execute_spec(_spec("T001", operation="formula", input_evidence=[p4], method_evidence=[p4], parameters={
        "expression": "100 * k / n", "variables": {"k": {"literal": 18, "anchor": p4}, "n": {"literal": 149, "anchor": p4}}}), store, parsons)
    assert compare(total, _rv("12%", 12, p1, "percent")).match_status == "exact_match"
    rda = execute_spec(_spec("T002", operation="cohort_count", input_evidence=[f"{parsons}:data/ParsonsGBM08.rda:GeneAlterGBM"],
                             method_evidence=[p1], population={"filters": [{"column": "Gene__symbol", "op": "==", "value": "IDH1"}]},
                             parameters={"distinct": "Sample"}), store, parsons)
    assert rda.status == "ok" and rda.computed_value == 4  # discovery screen only: Table 2 needs the prevalence screen too


# ---------------------------------------------------------------- validator on real data


def test_validator_accepts_correct_specs_and_rejects_traps(starter_run, starter_root, cohen):
    from reviewer.compiler.validation import SpecValidator, validate_reported

    store = starter_run.store
    v = SpecValidator(store, cohen)
    good = _stage_rate(cohen, "II", "median_of_groups", "T001")
    assert v.validate(good) == []
    wrong_value = good.model_copy(update={"population": {"filters": [{"column": "AJCC Stage", "op": "==", "value": "Stage II"}]}})
    errors = v.validate(wrong_value)
    assert any("never occur" in e and "'II'" in e for e in errors), errors
    p3 = pdf_anchor_id(cohen, "paper.pdf", 3)
    assert validate_reported(_rv("73%", 73, p3, "percent"), store, cohen) == []
    assert validate_reported(_rv("91.7%", 91.7, p3, "percent"), store, cohen) != []  # not printed on p3

    mathys = find_paper(starter_root, "Mathys").name
    ex = sheet_anchor_id(mathys, MATHYS_XLSX, "Ex")
    mv = SpecValidator(store, mathys)
    base = dict(operation="log2_fold_change", input_evidence=[ex], method_evidence=[pdf_anchor_id(mathys, "paper.pdf", 1)],
                qualifier_policy="exclude_qualified")
    ok = _spec("T001", parameters={"numerator": "Y", "denominator": "Z", "select": {"column": "W", "equals": "DYNLL1"}}, **base)
    trap = _spec("T002", parameters={"numerator": "Y", "denominator": "Z", "select": {"column": "A", "equals": "DYNLL1"}}, **base)
    assert mv.validate(ok) == []
    assert any("different side-by-side block" in e for e in mv.validate(trap))

    stritt = find_paper(starter_root, "Strittmatter").name
    sp3 = pdf_anchor_id(stritt, "paper.pdf", 3)
    assert validate_reported(_rv("± 0.06", 0.06, sp3), store, stritt, {sp3}) == []
    sv = SpecValidator(store, stritt)
    lit = _spec("T001", operation="formula", input_evidence=[sp3], method_evidence=[sp3], parameters={
        "expression": "sqrt(p * (1 - p) / (2 * n))", "variables": {"p": {"literal": 0.50, "anchor": sp3}, "n": {"literal": 30, "anchor": sp3}}})
    assert sv.validate(lit) == []


# ---------------------------------------------------------------- Strittmatter: a script's p-value is never trusted by its name


TWO_PROPORTION_Z = """p1 = float(df['reported_e4_allele_frequency'].iloc[0])
p2 = float(df['reported_e4_allele_frequency'].iloc[1])
n1 = 2 * float(df['people'].iloc[0])
n2 = 2 * float(df['people'].iloc[1])
z = (p1 - p2) / math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
result = 2 * (1 - stats.norm.cdf(abs(z)))
"""


def test_strittmatter_script_p_value_is_an_unconfirmed_discrepancy_never_a_verdict(starter_run, starter_root):
    # The paper prints Z = 2.44, P = 0.014 for the e4 frequency difference and cites another paper for the test. An
    # unpooled two-proportion z test on the printed frequencies gives a far smaller p-value. Whether that is the paper's
    # test, sidedness and sample cannot be established, so the gap is reported as unconfirmed, never as a contradiction;
    # and the same script landing inside a printed bound does not verify the bound either.
    from reviewer.execution.comparator import CODE_NOTE, CODE_P_MATCH, CODE_P_NOTE, compare_bound

    stritt = find_paper(starter_root, "Strittmatter").name
    p1 = pdf_anchor_id(stritt, "paper.pdf", 1)
    csv = f"{stritt}:data/reported_e4_frequency_one_patient_per_family.csv"
    receipt = execute_spec(_spec("T201", operation="python_code", input_evidence=[csv], method_evidence=[p1], parameters={
        "code": TWO_PROPORTION_Z, "scale": "raw", "report": "two-sided p-value of a two-proportion z test"}),
        starter_run.store, stritt)
    assert receipt.status == "ok", receipt.stderr
    assert receipt.lane == "checked_code" and receipt.computed_value < 1e-4

    printed = compare_bound(receipt, [_rv("P = 0.014", 0.014, p1)])[0]
    assert printed.match_status == "unassessable"
    assert printed.notes.startswith(CODE_NOTE) and CODE_P_NOTE in printed.notes

    bound = compare_bound(receipt, [_rv("P < 0.05", 0.05, p1, relation="<")])[0]
    assert bound.match_status == "unassessable" and bound.notes.startswith(CODE_P_MATCH)
