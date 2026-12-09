"""General-statistics operators: OLS regression, quantiles/IQR, classification metrics, paired tests, k-group tests.

Every expected value is hand-computed from the synthetic workbook below (closed-form formulas, rank sums
counted by hand, exact null distributions enumerated), with scipy used only as an independent cross-check
or for distribution tails (t, F, chi-square). No starter papers, no network.

Hand-computed truths:
- Reg (Group A): x = 1..5, y = 2,4,5,4,5 -> slope 0.6, intercept 2.2, SSR 2.4, SST 6, R2 0.6, sigma2 0.8,
  SE(slope) = sqrt(0.8/10), SE(intercept) = sqrt(0.8 * (1/5 + 9/10)); HC0 var(slope) = sum((x-xbar)^2 e^2)/Sxx^2 = 0.0344,
  HC1 = 5/3 * HC0. Through the origin: slope 66/55 = 1.2, SSR 6.8, uncentered R2 = 1 - 6.8/86.
  Two incomplete Group A rows (blank y, 'NA' x) are dropped; Group B rows are outside the population.
- Multi: orthogonal centered predictors x1 = (-2..2), x2 = (2,-1,-2,-1,2), y = 3 + 0.5 x1 - x2 + e with e orthogonal
  to (1, x1, x2) -> coefficients exactly 3, 0.5, -1; SSR 2.5, df 2, X'X = diag(5, 10, 14), SST 19.
- Quant (Group A, values 1..8 shuffled, plus a blank and 'NA'): linear q1 2.75, q3 6.25, p40 3.8, p90 7.3;
  weibull (type 6) q1 2.25, q3 6.75, p40 3.6. Group B (10, 20, 30, 40): linear iqr 15, weibull iqr 25.
- Clf: TP 4, FN 2, FP 1, TN 3 (labels in mixed case), plus one blank-truth and one blank-prediction row.
- Paired (Group A): d = before - after = 1.5, -0.5, 2, 3, 2.5, 1; ranks of |d| = 3,1,4,6,5,2 -> W+ 20, W- 1.
  Group Z holds two zero differences.
- Groups: A (1,2,3), B (4,6), C (5,7,8,12) -> F = (62/2)/(30/6) = 6.2; ranks R = 6, 10, 29 -> H = 6.3.
  Value2 has ties: A (1,2,2), B (2,3), C (3,4,5,5).
"""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest
from pydantic import ValidationError
from scipy import stats

from reviewer.adjudication.uncertainty import operator_level
from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.validation import SpecValidator
from reviewer.evidence.models import EvidenceAnchor, PaperEvidenceIndex, SourceFile
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.comparator import compare
from reviewer.execution.executor import execute_spec
from reviewer.execution.operators import (
    ClassificationMetricsParams,
    GroupedAggregateParams,
    LinearRegressionParams,
    operator_catalogue,
)
from reviewer.execution.receipts import ReportedValue
from reviewer.ingestion.cache import RunCache
from reviewer.ingestion.table_loader import profile_grid

PID = "general_stats"
XLSX = "data/measurements.xlsx"
XLSX_SHA = "c" * 64
PDF_SHA = "d" * 64
P1 = f"{PID}:paper.pdf:p1"
METHODS = "Methods. Outcomes were regressed on exposure by least squares; groups were compared with standard tests."


def _sheet(title: str, header: list[str], rows: list[list]) -> list[list]:
    blank = [None] * len(header)
    return [[title] + blank[1:], list(blank), header, *rows]


SHEETS = {
    "Reg": _sheet("Table 1. Regression data", ["Row", "Y", "X", "Group", "X2dup", "Const"], [
        [1, 2, 1, "A", 2, 3], [2, 4, 2, "A", 4, 3], [3, 5, 3, "A", 6, 3], [4, 4, 4, "A", 8, 3], [5, 5, 5, "A", 10, 3],
        [6, None, 6, "A", 12, 3],     # blank outcome: dropped
        [7, 3, "NA", "A", None, 3],   # non-numeric predictor: dropped
        [8, 50, 1, "B", 2, 3], [9, -20, 9, "B", 18, 3],
    ]),
    "Multi": _sheet("Table 2. Two predictors", ["Row", "Y", "X1", "X2"], [
        [1, -0.5, -2, 2], [2, 4.5, -1, -1], [3, 5, 0, -2], [4, 3.5, 1, -1], [5, 2.5, 2, 2],
    ]),
    "Quant": _sheet("Table 3. Values", ["Row", "Value", "Group"], [
        [1, 5, "A"], [2, 1, "A"], [3, 8, "A"], [4, 3, "A"], [5, 7, "A"], [6, 2, "A"], [7, 6, "A"], [8, 4, "A"],
        [9, None, "A"], [10, "NA", "A"],
        [11, 10, "B"], [12, 20, "B"], [13, 30, "B"], [14, 40, "B"],
    ]),
    "Clf": _sheet("Table 4. Predictions", ["Row", "Truth", "Pred", "PredNeg", "TruthN", "PredN"], [
        [1, "Pos", "pos", "neg", 1, 1], [2, "pos", "pos", "neg", 1, 1], [3, "POS", "pos", "neg", 1, 1], [4, "pos", " pos ", "neg", 1, 1],
        [5, "pos", "neg", "neg", 1, 0], [6, "pos", "neg", "neg", 1, 0],
        [7, "neg", "pos", "neg", 0, 1],
        [8, "neg", "neg", "neg", 0, 0], [9, "neg", "neg", "neg", 0, 0], [10, "neg", "neg", "neg", 0, 0],
        [11, "pos", None, "neg", 1, None],   # blank prediction: dropped
        [12, None, "neg", "neg", None, 0],   # blank truth: dropped
    ]),
    "Paired": _sheet("Table 5. Before and after", ["Row", "Before", "After", "Group"], [
        [1, 10, 8.5, "A"], [2, 12, 12.5, "A"], [3, 9, 7, "A"], [4, 14, 11, "A"], [5, 11, 8.5, "A"], [6, 8, 7, "A"],
        [7, 13, None, "A"], [8, "NA", 6, "A"],   # incomplete pairs: dropped
        [9, 5, 5, "Z"], [10, 6, 6, "Z"],         # zero differences
    ]),
    "Groups": _sheet("Table 6. Three arms", ["Row", "Value", "Arm", "Value2"], [
        [1, 1, "A", 1], [2, 2, "A", 2], [3, 3, "A", 2],
        [4, 4, "B", 2], [5, 6, "B", 3],
        [6, 5, "C", 3], [7, 7, "C", 4], [8, 8, "C", 5], [9, 12, "C", 5],
        [10, None, "A", None],     # blank value: dropped
        [11, 100, None, 100],      # blank group: dropped
        [12, "NA", "D", "NA"],     # a group without numeric values
    ]),
}


def anchor(sheet: str) -> str:
    return f"{PID}:{XLSX}:{sheet}"


def build_store(root) -> EvidenceStore:
    (root / PID / "data").mkdir(parents=True, exist_ok=True)
    cache = RunCache(root / "out" / ".cache")
    cache.save("grid", XLSX_SHA, SHEETS)
    anchors = [EvidenceAnchor(anchor_id=f"{PID}:{XLSX}", paper_id=PID, source_path=XLSX, source_type="excel_sheet",
                              location={"kind": "excel", "sheets": list(SHEETS)}, content_excerpt="Workbook", sha256=XLSX_SHA)]
    for name, grid in SHEETS.items():
        anchors.append(EvidenceAnchor(anchor_id=anchor(name), paper_id=PID, source_path=XLSX, source_type="excel_sheet",
                                      location=profile_grid(grid, name), content_excerpt=name, sha256=XLSX_SHA))
    anchors.append(EvidenceAnchor(anchor_id=f"{PID}:paper.pdf", paper_id=PID, source_path="paper.pdf", source_type="pdf_text",
                                  location={"kind": "main_pdf", "pages": 1}, content_excerpt="PDF, 1 page", sha256=PDF_SHA))
    anchors.append(EvidenceAnchor(anchor_id=P1, paper_id=PID, source_path="paper.pdf", source_type="pdf_text",
                                  location={"page": 1, "page_class": "text", "needs_vision": False}, content_excerpt=METHODS, sha256=PDF_SHA))
    files = [SourceFile(source_path="paper.pdf", kind="main_pdf", size_bytes=1, sha256=PDF_SHA),
             SourceFile(source_path=XLSX, kind="excel", size_bytes=1, sha256=XLSX_SHA)]
    index = PaperEvidenceIndex(paper_id=PID, root_dir=str(root / PID), main_pdf="paper.pdf", files=files, anchors=anchors)
    return EvidenceStore({PID: index}, cache)


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return build_store(tmp_path_factory.mktemp("general_stats_store"))


def spec(operation: str, sheet: str, parameters: dict, test_id: str = "T001", **kw) -> SIRTestSpec:
    kw.setdefault("qualifier_policy", "exclude_qualified")
    return SIRTestSpec(test_id=test_id, claim_id=1, operation=operation, input_evidence=[anchor(sheet)], method_evidence=[P1],
                       parameters=parameters, **kw)


def run(store, operation: str, sheet: str, parameters: dict, **kw):
    return execute_spec(spec(operation, sheet, parameters, **kw), store, PID)


def ok_value(receipt):
    assert receipt.status == "ok", receipt.stderr
    return receipt.computed_value


GROUP_A = {"filters": [{"column": "Group", "op": "==", "value": "A"}]}

# ---------------------------------------------------------------- linear regression

SLOPE_SE = math.sqrt(0.8 / 10)
SLOPE_T = 0.6 / SLOPE_SE


@pytest.mark.parametrize("report,expected", [
    ("coefficient", 0.6),
    ("std_error", SLOPE_SE),
    ("t_statistic", SLOPE_T),
    ("p_value", 2 * stats.t.sf(SLOPE_T, 3)),
    ("intercept", 2.2),
    ("r_squared", 0.6),
    ("adj_r_squared", 1 - 0.4 * 4 / 3),
    ("n", 5),
])
def test_simple_regression_every_report_matches_closed_form(store, report, expected):
    r = run(store, "linear_regression", "Reg", {"outcome": "Y", "predictor": "X", "report": report}, population=GROUP_A)
    assert ok_value(r) == pytest.approx(expected, rel=1e-9)
    meta = r.computed_metadata
    assert meta["n"] == 5 and meta["n_dropped_incomplete"] == 2 and meta["df_resid"] == 3 and meta["se_type"] == "classical"
    assert meta["scale"] == ("count" if report == "n" else "raw")
    assert meta["coefficients"]["(intercept)"]["std_error"] == pytest.approx(math.sqrt(0.8 * (1 / 5 + 9 / 10)))
    assert meta["predictor"] == "C: X" and meta["outcome"] == "B: Y" and meta["r_squared_definition"].startswith("centered")


def test_simple_regression_cross_checks_against_linregress(store):
    lr = stats.linregress([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])
    got = {rep: ok_value(run(store, "linear_regression", "Reg", {"outcome": "Y", "predictor": "X", "report": rep}, population=GROUP_A))
           for rep in ("coefficient", "intercept", "std_error", "p_value", "r_squared")}
    assert got["coefficient"] == pytest.approx(lr.slope) and got["intercept"] == pytest.approx(lr.intercept)
    assert got["std_error"] == pytest.approx(lr.stderr) and got["p_value"] == pytest.approx(lr.pvalue)
    assert got["r_squared"] == pytest.approx(lr.rvalue ** 2)


@pytest.mark.parametrize("predictor,covariate,report,expected", [
    ("X1", "X2", "coefficient", 0.5),
    ("X2", "X1", "coefficient", -1.0),
    ("X1", "X2", "intercept", 3.0),
    ("X1", "X2", "std_error", math.sqrt(1.25 / 10)),
    ("X2", "X1", "std_error", math.sqrt(1.25 / 14)),
    ("X2", "X1", "t_statistic", -1 / math.sqrt(1.25 / 14)),
    ("X1", "X2", "p_value", 2 * stats.t.sf(0.5 / math.sqrt(1.25 / 10), 2)),
    ("X1", "X2", "r_squared", 1 - 2.5 / 19),
    ("X2", "X1", "adj_r_squared", 1 - (2.5 / 19) * 4 / 2),
])
def test_multiple_regression_orthogonal_design(store, predictor, covariate, report, expected):
    r = run(store, "linear_regression", "Multi", {"outcome": "Y", "predictor": predictor, "covariates": [covariate], "report": report})
    assert ok_value(r) == pytest.approx(expected, rel=1e-9)
    meta = r.computed_metadata
    assert meta["df_resid"] == 2 and meta["covariates"] == [{"X1": "C: X1", "X2": "D: X2"}[covariate]]
    assert meta["coefficients"]["(intercept)"]["std_error"] == pytest.approx(math.sqrt(1.25 / 5))


def test_regression_through_the_origin_uses_uncentered_r_squared(store):
    base = {"outcome": "Y", "predictor": "X", "intercept": False}
    vals = {rep: run(store, "linear_regression", "Reg", {**base, "report": rep}, population=GROUP_A)
            for rep in ("coefficient", "std_error", "r_squared", "adj_r_squared")}
    assert ok_value(vals["coefficient"]) == pytest.approx(66 / 55)
    assert ok_value(vals["std_error"]) == pytest.approx(math.sqrt(6.8 / 4 / 55))
    assert ok_value(vals["r_squared"]) == pytest.approx(1 - 6.8 / 86)
    assert ok_value(vals["adj_r_squared"]) == pytest.approx(1 - (6.8 / 86) * 5 / 4)
    meta = vals["coefficient"].computed_metadata
    assert meta["df_resid"] == 4 and "(intercept)" not in meta["coefficients"] and meta["r_squared_definition"].startswith("uncentered")


def test_hc1_robust_standard_error_matches_the_simple_regression_sandwich(store):
    hc1_se = math.sqrt(5 / 3 * 3.44 / 100)  # n/(n-k) * sum((x - xbar)^2 e^2) / Sxx^2
    base = {"outcome": "Y", "predictor": "X", "se_type": "hc1"}
    se = ok_value(run(store, "linear_regression", "Reg", {**base, "report": "std_error"}, population=GROUP_A))
    p = ok_value(run(store, "linear_regression", "Reg", {**base, "report": "p_value"}, population=GROUP_A))
    coef = ok_value(run(store, "linear_regression", "Reg", {**base, "report": "coefficient"}, population=GROUP_A))
    assert se == pytest.approx(hc1_se, rel=1e-9) and coef == pytest.approx(0.6)
    assert p == pytest.approx(2 * stats.t.sf(0.6 / hc1_se, 3), rel=1e-9)


def test_regression_missing_covariate_is_a_clean_error_receipt(store):
    r = run(store, "linear_regression", "Reg", {"outcome": "Y", "predictor": "X", "covariates": ["Income"]}, population=GROUP_A)
    assert r.status == "missing_data" and r.computed_value is None and "no column 'Income'" in r.stderr


@pytest.mark.parametrize("params,population,needle", [
    ({"outcome": "Y", "predictor": "X"}, {"filters": [{"column": "Row", "op": "<=", "value": 2}]}, "too few complete rows"),
    ({"outcome": "Y", "predictor": "X", "covariates": ["X2dup"]}, GROUP_A, "collinear"),
    ({"outcome": "Y", "predictor": "Const"}, GROUP_A, "collinear"),
    ({"outcome": "Y", "predictor": "Group"}, GROUP_A, "no numeric values"),
    ({"outcome": "X2dup", "predictor": "X", "report": "p_value"}, GROUP_A, "exact"),
])
def test_regression_degenerate_inputs_fail_cleanly(store, params, population, needle):
    r = run(store, "linear_regression", "Reg", params, population=population)
    assert r.status == "missing_data" and r.computed_value is None and needle in r.stderr, r.stderr


def test_regression_exact_fit_still_reports_its_coefficient(store):
    assert ok_value(run(store, "linear_regression", "Reg", {"outcome": "X2dup", "predictor": "X"}, population=GROUP_A)) == pytest.approx(2.0)


def test_regression_parameter_model_rejects_inconsistent_specs(store):
    with pytest.raises(ValidationError, match="intercept=true"):
        LinearRegressionParams(outcome="Y", predictor="X", intercept=False, report="intercept")
    with pytest.raises(ValidationError, match="different columns"):
        LinearRegressionParams(outcome="Y", predictor="X", covariates=["y"])
    r = run(store, "linear_regression", "Reg", {"outcome": "Y", "predictor": "X", "intercept": False, "report": "intercept"})
    assert r.status == "runtime_error" and "intercept=true" in r.stderr


# ---------------------------------------------------------------- quantiles / IQR


@pytest.mark.parametrize("statistic,percentile,method,expected", [
    ("q1", None, "linear", 2.75),
    ("q3", None, "linear", 6.25),
    ("iqr", None, "linear", 3.5),
    ("percentile", 40, "linear", 3.8),
    ("percentile", 90, "linear", 7.3),
    ("q1", None, "weibull", 2.25),
    ("q3", None, "weibull", 6.75),
    ("iqr", None, "weibull", 4.5),
    ("percentile", 40, "weibull", 3.6),
])
def test_quantiles_match_hand_interpolation(store, statistic, percentile, method, expected):
    params = {"column": "Value", "statistic": statistic, "quantile_method": method}
    if percentile is not None:
        params["percentile"] = percentile
    r = run(store, "grouped_aggregate", "Quant", params, population=GROUP_A)
    assert ok_value(r) == pytest.approx(expected, rel=1e-12)
    meta = r.computed_metadata
    assert meta["n_used"] == 8  # the blank and 'NA' cells are dropped
    assert meta["quantile"]["method"] == method and QUANTILE_TYPE[method] in meta["quantile"]["convention"]
    assert meta["quantile"]["percentiles"] == ([25.0, 75.0] if statistic == "iqr" else [{"q1": 25.0, "q3": 75.0}.get(statistic, percentile)])


QUANTILE_TYPE = {"linear": "Hyndman-Fan type 7", "weibull": "Hyndman-Fan type 6"}


def test_quantile_metadata_names_the_convention(store):
    r = run(store, "grouped_aggregate", "Quant", {"column": "Value", "statistic": "q1"}, population=GROUP_A)
    conv = r.computed_metadata["quantile"]["convention"]
    assert "numpy method='linear'" in conv and "R quantile() default" in conv and "QUARTILE.INC" in conv
    w = run(store, "grouped_aggregate", "Quant", {"column": "Value", "statistic": "q1", "quantile_method": "weibull"}, population=GROUP_A)
    assert "type 6" in w.computed_metadata["quantile"]["convention"] and "SPSS" in w.computed_metadata["quantile"]["convention"]
    plain = run(store, "grouped_aggregate", "Quant", {"column": "Value", "statistic": "median"}, population=GROUP_A)
    assert ok_value(plain) == 4.5 and "quantile" not in plain.computed_metadata


def test_iqr_per_group(store):
    lin = run(store, "grouped_aggregate", "Quant", {"column": "Value", "statistic": "iqr"}, group_by=["Group"])
    wei = run(store, "grouped_aggregate", "Quant", {"column": "Value", "statistic": "iqr", "quantile_method": "weibull"}, group_by=["Group"])
    assert ok_value(lin) == pytest.approx({"A": 3.5, "B": 15.0})
    assert ok_value(wei) == pytest.approx({"A": 4.5, "B": 25.0})


@pytest.mark.parametrize("params,needle", [
    ({"column": "Value", "statistic": "percentile"}, "needs percentile"),
    ({"column": "Value", "statistic": "mean", "percentile": 50}, "needs percentile"),
    ({"column": "Value", "statistic": "mean", "quantile_method": "weibull"}, "quantile_method applies only"),
    ({"column": "Value", "statistic": "percentile", "percentile": 101}, "less than or equal to 100"),
])
def test_quantile_parameters_are_validated(params, needle):
    with pytest.raises(ValidationError, match=needle):
        GroupedAggregateParams.model_validate(params)


# ---------------------------------------------------------------- classification metrics

TP, FP, TN, FN = 4, 1, 3, 2


@pytest.mark.parametrize("report,expected,scale", [
    ("accuracy", (TP + TN) / 10, "proportion"),
    ("precision", TP / (TP + FP), "proportion"),
    ("recall", TP / (TP + FN), "proportion"),
    ("sensitivity", TP / (TP + FN), "proportion"),
    ("specificity", TN / (TN + FP), "proportion"),
    ("npv", TN / (TN + FN), "proportion"),
    ("f1", 2 * TP / (2 * TP + FP + FN), "proportion"),
    ("balanced_accuracy", (TP / (TP + FN) + TN / (TN + FP)) / 2, "proportion"),
    ("tp", TP, "count"), ("fp", FP, "count"), ("tn", TN, "count"), ("fn", FN, "count"),
])
def test_classification_metrics_from_a_hand_counted_confusion_matrix(store, report, expected, scale):
    r = run(store, "classification_metrics", "Clf", {"true_column": "Truth", "predicted_column": "Pred", "positive_label": "pos", "report": report})
    assert ok_value(r) == pytest.approx(expected, rel=1e-12)
    meta = r.computed_metadata
    assert meta["scale"] == scale and meta["confusion_matrix"] == {"tp": TP, "fp": FP, "tn": TN, "fn": FN}
    assert meta["n"] == 10 and meta["n_dropped_blank_label"] == 2


def test_classification_with_numeric_labels(store):
    r = run(store, "classification_metrics", "Clf", {"true_column": "TruthN", "predicted_column": "PredN", "positive_label": 1, "report": "f1"})
    assert ok_value(r) == pytest.approx(8 / 11) and r.computed_metadata["confusion_matrix"] == {"tp": TP, "fp": FP, "tn": TN, "fn": FN}


def test_classification_undefined_metrics_fail_cleanly(store):
    base = {"true_column": "Truth", "predicted_column": "PredNeg", "positive_label": "pos"}
    prec = run(store, "classification_metrics", "Clf", {**base, "report": "precision"})  # nothing predicted positive
    assert prec.status == "missing_data" and prec.computed_value is None and "TP+FP=0" in prec.stderr
    # row 11 has a PredNeg label (only its Pred is blank), so 11 rows count here: 4 TN + 7 FN
    acc = run(store, "classification_metrics", "Clf", {**base, "report": "accuracy"})
    assert ok_value(acc) == pytest.approx(4 / 11) and acc.computed_metadata["confusion_matrix"] == {"tp": 0, "fp": 0, "tn": 4, "fn": 7}
    only_pos = {"filters": [{"column": "Truth", "op": "==", "value": "pos"}]}  # one true class only
    pos = {"true_column": "Truth", "predicted_column": "Pred", "positive_label": "pos"}
    spec_r = run(store, "classification_metrics", "Clf", {**pos, "report": "specificity"}, population=only_pos)
    assert spec_r.status == "missing_data" and "no actual negatives" in spec_r.stderr
    assert ok_value(run(store, "classification_metrics", "Clf", {**pos, "report": "recall"}, population=only_pos)) == pytest.approx(4 / 6)


def test_classification_unknown_positive_label_is_rejected(store):
    r = run(store, "classification_metrics", "Clf", {"true_column": "Truth", "predicted_column": "Pred", "positive_label": "malignant"})
    assert r.status == "missing_data" and "occurs in neither" in r.stderr
    with pytest.raises(ValidationError, match="single non-blank label"):
        ClassificationMetricsParams(true_column="Truth", predicted_column="Pred", positive_label=["pos", "neg"])


def test_classification_receipts_compare_on_the_right_scale(store):
    acc = run(store, "classification_metrics", "Clf", {"true_column": "Truth", "predicted_column": "Pred", "positive_label": "pos"})
    tp = run(store, "classification_metrics", "Clf", {"true_column": "Truth", "predicted_column": "Pred", "positive_label": "pos", "report": "tp"})
    printed = lambda text, value, unit: ReportedValue(claim_id=1, text=text, value=value, unit=unit, anchor=P1)  # noqa: E731
    assert compare(acc, printed("70%", 70, "percent")).match_status == "exact_match"
    assert compare(tp, printed("4", 4, "count")).match_status == "exact_match"


# ---------------------------------------------------------------- paired tests

D = np.array([1.5, -0.5, 2.0, 3.0, 2.5, 1.0])
PAIRED_T = D.mean() / (D.std(ddof=1) / math.sqrt(len(D)))


def _exact_signed_rank_tail(ranks: list[int], w: float) -> float:
    """P(W- <= w) under H0 by enumerating all 2^n sign assignments."""
    hits = sum(1 for signs in itertools.product((0, 1), repeat=len(ranks)) if sum(r for r, s in zip(ranks, signs) if s) <= w)
    return hits / 2 ** len(ranks)


@pytest.mark.parametrize("method,report,alternative,expected", [
    ("ttest_paired", "statistic", "two-sided", PAIRED_T),
    ("ttest_paired", "p_value", "two-sided", 2 * stats.t.sf(PAIRED_T, 5)),
    ("ttest_paired", "p_value", "greater", stats.t.sf(PAIRED_T, 5)),
    ("ttest_paired", "mean_difference", "two-sided", 9.5 / 6),
    ("ttest_paired", "median_difference", "two-sided", 1.75),
    ("wilcoxon", "statistic", "two-sided", 1.0),                                       # min(W+ = 20, W- = 1)
    ("wilcoxon", "p_value", "two-sided", 2 * _exact_signed_rank_tail([1, 2, 3, 4, 5, 6], 1)),  # 4/64
    ("wilcoxon", "statistic", "greater", 20.0),                                        # W+
    ("wilcoxon", "p_value", "greater", _exact_signed_rank_tail([1, 2, 3, 4, 5, 6], 1)),        # 2/64
])
def test_paired_tests_match_hand_computation(store, method, report, alternative, expected):
    r = run(store, "paired_test", "Paired", {"column_a": "Before", "column_b": "After", "method": method, "report": report,
                                             "alternative": alternative}, population=GROUP_A)
    assert ok_value(r) == pytest.approx(expected, rel=1e-9)
    meta = r.computed_metadata
    assert meta["n_pairs"] == 6 and meta["n_dropped_incomplete"] == 2 and meta["difference"] == "B: Before - C: After"
    if method == "wilcoxon":
        assert meta["test"]["rank_sum_positive"] == 20 and meta["test"]["rank_sum_negative"] == 1 and meta["test"]["has_ties"] is False
    else:
        assert meta["test"]["df"] == 5


def test_paired_t_matches_one_sample_t_on_differences(store):
    p = ok_value(run(store, "paired_test", "Paired", {"column_a": "Before", "column_b": "After", "method": "ttest_paired"}, population=GROUP_A))
    assert p == pytest.approx(stats.ttest_1samp(D, 0.0).pvalue, rel=1e-12)
    assert 2 * _exact_signed_rank_tail([1, 2, 3, 4, 5, 6], 1) == pytest.approx(0.0625)


def test_wilcoxon_drops_zero_differences(store):
    with_zeros = {"filters": [{"column": "Group", "op": "in", "value": ["A", "Z"]}]}
    r = run(store, "paired_test", "Paired", {"column_a": "Before", "column_b": "After", "method": "wilcoxon", "report": "statistic"},
            population=with_zeros)
    assert ok_value(r) == 1.0 and r.computed_metadata["test"]["n_zero_dropped"] == 2 and r.computed_metadata["n_pairs"] == 8


@pytest.mark.parametrize("method,population,needle", [
    ("wilcoxon", {"filters": [{"column": "Group", "op": "==", "value": "Z"}]}, "every paired difference is zero"),
    ("ttest_paired", {"filters": [{"column": "Group", "op": "==", "value": "Z"}]}, "every paired difference is the same"),
    ("ttest_paired", {"filters": [{"column": "Row", "op": "==", "value": 1}]}, "fewer than 2 complete pairs"),
])
def test_paired_degenerate_inputs_fail_cleanly(store, method, population, needle):
    r = run(store, "paired_test", "Paired", {"column_a": "Before", "column_b": "After", "method": method}, population=population)
    assert r.status == "missing_data" and r.computed_value is None and needle in r.stderr, r.stderr


# ---------------------------------------------------------------- k-group tests


def _kruskal_by_hand(groups: list[list[float]]) -> float:
    pooled = np.concatenate(groups)
    ranks = stats.rankdata(pooled)  # average ranks for ties
    n = len(pooled)
    sums, start = [], 0
    for g in groups:
        sums.append(ranks[start:start + len(g)].sum())
        start += len(g)
    h = 12 / (n * (n + 1)) * sum(s ** 2 / len(g) for s, g in zip(sums, groups)) - 3 * (n + 1)
    ties = [c for c in np.unique(pooled, return_counts=True)[1] if c > 1]
    return h / (1 - sum(t ** 3 - t for t in ties) / (n ** 3 - n))


@pytest.mark.parametrize("method,column,report,expected", [
    ("anova", "Value", "statistic", (62 / 2) / (30 / 6)),
    ("anova", "Value", "p_value", stats.f.sf(6.2, 2, 6)),
    ("kruskal", "Value", "statistic", 6.3),
    ("kruskal", "Value", "p_value", math.exp(-6.3 / 2)),  # chi-square, 2 df
    ("kruskal", "Value2", "statistic", 6.0027777777777778 / 0.95),
    ("kruskal", "Value2", "p_value", stats.chi2.sf(6.0027777777777778 / 0.95, 2)),
])
def test_k_group_tests_match_hand_computation(store, method, column, report, expected):
    r = run(store, "k_group_test", "Groups", {"value_column": column, "group_column": "Arm", "method": method, "report": report})
    assert ok_value(r) == pytest.approx(expected, rel=1e-9)
    meta = r.computed_metadata
    assert meta["k_groups"] == 3 and meta["n_total"] == 9 and meta["groups_without_values"] == ["D"]
    assert {g: v["n"] for g, v in meta["per_group"].items()} == {"A": 3, "B": 2, "C": 4}
    if method == "anova":
        assert (meta["test"]["df_between"], meta["test"]["df_within"]) == (2, 6)


def test_kruskal_hand_formula_agrees_with_tie_correction():
    assert _kruskal_by_hand([[1, 2, 3], [4, 6], [5, 7, 8, 12]]) == pytest.approx(6.3)
    assert _kruskal_by_hand([[1, 2, 2], [2, 3], [3, 4, 5, 5]]) == pytest.approx(6.0027777777777778 / 0.95)


def test_two_group_anova_equals_student_t_squared(store):
    base = {"value_column": "Value", "group_column": "Arm", "groups": ["A", "C"], "method": "anova"}
    f = ok_value(run(store, "k_group_test", "Groups", {**base, "report": "statistic"}))
    p = ok_value(run(store, "k_group_test", "Groups", {**base, "report": "p_value"}))
    tt = stats.ttest_ind([1, 2, 3], [5, 7, 8, 12], equal_var=True)
    assert f == pytest.approx(tt.statistic ** 2) and p == pytest.approx(tt.pvalue)


@pytest.mark.parametrize("params,population,needle", [
    ({"groups": ["A", "Zed"]}, {}, "never occur"),
    ({"groups": ["A", "D"]}, {}, "no numeric values"),
    ({"groups": ["A", "a"]}, {}, "more than once"),
    ({}, {"filters": [{"column": "Arm", "op": "==", "value": "A"}]}, "at least 2 groups"),
])
def test_k_group_degenerate_inputs_fail_cleanly(store, params, population, needle):
    r = run(store, "k_group_test", "Groups", {"value_column": "Value", "group_column": "Arm", "method": "anova", **params},
            population=population)
    assert r.status == "missing_data" and r.computed_value is None and needle in r.stderr, r.stderr


# ---------------------------------------------------------------- catalogue, validator, scope

NEW_SPECS = [
    ("linear_regression", "Reg", {"outcome": "Y", "predictor": "X", "covariates": ["Const"], "report": "p_value"}),
    ("classification_metrics", "Clf", {"true_column": "Truth", "predicted_column": "Pred", "positive_label": "pos", "report": "f1"}),
    ("paired_test", "Paired", {"column_a": "Before", "column_b": "After", "method": "wilcoxon"}),
    ("k_group_test", "Groups", {"value_column": "Value", "group_column": "Arm", "groups": ["A", "B"], "method": "kruskal"}),
    ("grouped_aggregate", "Quant", {"column": "Value", "statistic": "percentile", "percentile": 90}),
]


def test_catalogue_lists_every_new_operator_and_field():
    cat = operator_catalogue()
    for needle in ("linear_regression(outcome: str, predictor: str, covariates?: [str], categorical?: [str]",
                   "intercept?: bool, se_type?: classical|hc1",
                   "coefficient|std_error|t_statistic|p_value|ci_lower|ci_upper|f_statistic|f_p_value|intercept|r_squared|adj_r_squared|n",
                   "logistic_regression(outcome: str, event?: any, predictor: str, covariates?: [str]",
                   "odds_ratio|or_ci_lower|or_ci_upper|coefficient|std_error|z_statistic|p_value|n",
                   "method: chi2|fisher|mantel_haenszel",
                   "classification_metrics(true_column: str, predicted_column: str, positive_label: any",
                   "accuracy|precision|recall|sensitivity|specificity|npv|f1|balanced_accuracy|tp|fp|tn|fn",
                   "paired_test(column_a: str, column_b: str, method: ttest_paired|wilcoxon",
                   "k_group_test(value_column: str, group_column: str, groups?: [any], method: anova|kruskal",
                   "q1|q3|iqr|percentile, percentile?: number, quantile_method?: linear|weibull"):
        assert needle in cat, needle


@pytest.mark.parametrize("operation,sheet,params", NEW_SPECS)
def test_validator_accepts_well_formed_new_specs_and_scope_is_raw(store, operation, sheet, params):
    s = spec(operation, sheet, params)
    assert SpecValidator(store, PID).validate(s) == []
    assert operator_level(s) == "raw"


@pytest.mark.parametrize("operation,sheet,params,needle", [
    ("linear_regression", "Reg", {"outcome": "Y", "predictor": "Income"}, "parameters.predictor: no column 'Income'"),
    ("linear_regression", "Reg", {"outcome": "Wealth", "predictor": "X"}, "parameters.outcome: no column 'Wealth'"),
    ("linear_regression", "Reg", {"outcome": "Y", "predictor": "X", "covariates": ["Income"]},
     "parameters.covariates[0]: no column 'Income'"),
    ("classification_metrics", "Clf", {"true_column": "Label", "predicted_column": "Pred", "positive_label": "pos"},
     "parameters.true_column: no column 'Label'"),
    ("classification_metrics", "Clf", {"true_column": "Truth", "predicted_column": "Guess", "positive_label": "pos"},
     "parameters.predicted_column: no column 'Guess'"),
])
def test_validator_rejects_unknown_columns_in_new_fields(store, operation, sheet, params, needle):
    errors = SpecValidator(store, PID).validate(spec(operation, sheet, params))
    assert any(needle in e for e in errors), errors


def test_validator_needs_no_qualifier_policy_when_no_column_holds_qualified_cells(store):
    # these sheets hold numbers, blanks and 'NA' only: no qualified (censored) cell, so every policy, and none, computes
    # the same result. Columns that do hold qualified cells still need one (test_audit_fixes, test_execution).
    for op, sheet, params in NEW_SPECS:
        assert SpecValidator(store, PID).validate(spec(op, sheet, params, qualifier_policy=None)) == [], op
