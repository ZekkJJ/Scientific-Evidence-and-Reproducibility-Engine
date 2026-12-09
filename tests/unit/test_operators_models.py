"""Model operators: logistic regression, categorical predictors and interactions in OLS, F tests of a term, odds-ratio
confidence intervals and the Mantel-Haenszel estimate. Expected values are closed-form:

- 2x2 table a=12 (exposed, event), b=8, c=6, d=14 (n=40): OR = 168/48 = 3.5, Woolf var(log OR) = 1/12+1/8+1/6+1/14.
  A logistic model with one binary predictor is saturated, so its coefficient is log 3.5 and its Wald SE is exactly
  the Woolf SE; Pearson chi-square = 40 * 120^2 / (20*20*18*22) = 3.6364, and with one stratum the CMH statistic is
  that times (n-1)/n while the Robins-Breslow-Greenland variance equals Woolf's.
- Two identical strata (6, 4, 3, 7) pool to the same table: their Mantel-Haenszel OR is 6*7/(4*3) = 3.5.
- Arms A (1,2,3), B (4,6), C (5,7,8,12): means 2, 5, 8, so with A as reference the indicator coefficients are 3 and 6,
  and the F test of the arm term is the one-way ANOVA F = (62/2)/(30/6) = 6.2.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy import optimize, stats

from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.models import EvidenceAnchor, PaperEvidenceIndex, SourceFile
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.executor import execute_spec
from reviewer.ingestion.cache import RunCache
from reviewer.ingestion.table_loader import profile_grid

PID = "model_ops"
XLSX = "data/models.xlsx"
SHA = "e" * 64
P1 = f"{PID}:paper.pdf:p1"


def _sheet(title, header, rows):
    blank = [None] * len(header)
    return [[title] + blank[1:], list(blank), header, *rows]


def _two_by_two(prefix_rows, a, b, c, d, stratum):
    rows = ([["yes", 1, "sick", stratum]] * a + [["yes", 0, "well", stratum]] * b
            + [["no", 1, "sick", stratum]] * c + [["no", 0, "well", stratum]] * d)
    return [[len(prefix_rows) + i + 1, *r] for i, r in enumerate(rows)]


_S1 = _two_by_two([], 6, 4, 3, 7, "s1")
_S2 = _two_by_two(_S1, 6, 4, 3, 7, "s2")
SHEETS = {
    "Cases": _sheet("Table 1. Exposure and outcome", ["Row", "Exposed", "Event", "Status", "Site"], _S1 + _S2),
    "Arms": _sheet("Table 2. Three arms", ["Row", "Value", "Arm", "X"], [
        [1, 1, "A", 0.5], [2, 2, "A", 1.0], [3, 3, "A", 2.5], [4, 4, "B", 1.5], [5, 6, "B", 3.0],
        [6, 5, "C", 2.0], [7, 7, "C", 2.5], [8, 8, "C", 4.0], [9, 12, "C", 5.5], [10, None, "A", 1.0]]),
}
WOOLF_SE = math.sqrt(1 / 12 + 1 / 8 + 1 / 6 + 1 / 14)


def _logit_rows():
    """Two numeric covariates and a three-level factor, outcome drawn from a known logistic model (fixed seed)."""
    rng = np.random.RandomState(7)
    rows = []
    for i in range(240):
        age, dose, site = rng.normal(50, 10), rng.uniform(0, 4), ["north", "south", "west"][i % 3]
        eta = -4 + 0.05 * age + 0.6 * dose + {"north": 0.0, "south": 0.8, "west": -0.5}[site]
        rows.append([i + 1, int(rng.uniform() < 1 / (1 + math.exp(-eta))), round(age, 3), round(dose, 3), site])
    rows.append([241, None, 40.0, 1.0, "north"])  # incomplete: dropped
    return rows


SHEETS["Logit"] = _sheet("Table 3. Outcomes", ["Row", "Outcome", "Age", "Dose", "Site"], _logit_rows())


def anchor(sheet):
    return f"{PID}:{XLSX}:{sheet}"


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    root = tmp_path_factory.mktemp("model_ops")
    (root / PID / "data").mkdir(parents=True)
    cache = RunCache(root / "out" / ".cache")
    cache.save("grid", SHA, SHEETS)
    anchors = [EvidenceAnchor(anchor_id=f"{PID}:{XLSX}", paper_id=PID, source_path=XLSX, source_type="excel_sheet",
                              location={"kind": "excel", "sheets": list(SHEETS)}, content_excerpt="Workbook", sha256=SHA)]
    anchors += [EvidenceAnchor(anchor_id=anchor(n), paper_id=PID, source_path=XLSX, source_type="excel_sheet",
                               location=profile_grid(g, n), content_excerpt=n, sha256=SHA) for n, g in SHEETS.items()]
    anchors.append(EvidenceAnchor(anchor_id=P1, paper_id=PID, source_path="paper.pdf", source_type="pdf_text",
                                  location={"page": 1, "page_class": "text", "needs_vision": False},
                                  content_excerpt="Methods. Logistic regression and Mantel-Haenszel analysis.", sha256="f" * 64))
    files = [SourceFile(source_path="paper.pdf", kind="main_pdf", size_bytes=1, sha256="f" * 64),
             SourceFile(source_path=XLSX, kind="excel", size_bytes=1, sha256=SHA)]
    return EvidenceStore({PID: PaperEvidenceIndex(paper_id=PID, root_dir=str(root / PID), main_pdf="paper.pdf",
                                                  files=files, anchors=anchors)}, cache)


def value(store, operation, sheet, parameters):
    r = execute_spec(SIRTestSpec(test_id="T001", claim_id=1, operation=operation, input_evidence=[anchor(sheet)],
                                 method_evidence=[P1], parameters=parameters, qualifier_policy="exclude_qualified"), store, PID)
    assert r.status == "ok", r.stderr
    return r.computed_value


def failure(store, operation, sheet, parameters):
    r = execute_spec(SIRTestSpec(test_id="T001", claim_id=1, operation=operation, input_evidence=[anchor(sheet)],
                                 method_evidence=[P1], parameters=parameters, qualifier_policy="exclude_qualified"), store, PID)
    assert r.status != "ok"
    return r.stderr or r.reason or ""


LOGIT = {"outcome": "Event", "predictor": "Exposed", "categorical": ["Exposed"], "reference": {"Exposed": "no"}}


def test_logistic_regression_with_one_binary_predictor_is_the_two_by_two_odds_ratio(store):
    assert value(store, "logistic_regression", "Cases", LOGIT) == pytest.approx(3.5, rel=1e-9)
    assert value(store, "logistic_regression", "Cases", {**LOGIT, "report": "coefficient"}) == pytest.approx(math.log(3.5), rel=1e-9)
    assert value(store, "logistic_regression", "Cases", {**LOGIT, "report": "std_error"}) == pytest.approx(WOOLF_SE, rel=1e-7)
    z = math.log(3.5) / WOOLF_SE
    assert value(store, "logistic_regression", "Cases", {**LOGIT, "report": "p_value"}) == pytest.approx(2 * stats.norm.sf(z), rel=1e-6)
    lo = value(store, "logistic_regression", "Cases", {**LOGIT, "report": "or_ci_lower"})
    assert lo == pytest.approx(3.5 * math.exp(-1.959963984540054 * WOOLF_SE), rel=1e-6)
    # a text outcome with `event`, and the stratum as a categorical covariate (identical strata: no confounding)
    adj = {"outcome": "Status", "event": "sick", "predictor": "Exposed", "covariates": ["Site"],
           "categorical": ["Exposed", "Site"], "reference": {"Exposed": "no"}}
    assert value(store, "logistic_regression", "Cases", adj) == pytest.approx(3.5, rel=1e-7)
    assert "not coded 0/1" in failure(store, "logistic_regression", "Cases", {"outcome": "Status", "predictor": "Exposed",
                                                                              "categorical": ["Exposed"]})


def test_odds_ratio_confidence_interval_and_mantel_haenszel(store):
    table = {"row_column": "Exposed", "col_column": "Event", "method": "chi2", "row_level": "yes", "col_level": 1}
    woolf_lo = 3.5 * math.exp(-1.959963984540054 * WOOLF_SE)
    assert value(store, "contingency_test", "Cases", {**table, "report": "odds_ratio"}) == pytest.approx(3.5)
    assert value(store, "contingency_test", "Cases", {**table, "report": "ci_lower"}) == pytest.approx(woolf_lo, rel=1e-9)
    # the levels decide which odds ratio is computed: the other outcome level gives its reciprocal
    assert value(store, "contingency_test", "Cases", {**table, "col_level": 0, "report": "odds_ratio"}) == pytest.approx(1 / 3.5)
    mh = {"row_column": "Exposed", "col_column": "Event", "strata_column": "Site", "method": "mantel_haenszel",
          "row_level": "yes", "col_level": 1}
    assert value(store, "contingency_test", "Cases", {**mh, "report": "odds_ratio"}) == pytest.approx(3.5)
    # identical strata: the Robins-Breslow-Greenland interval equals Woolf's on the pooled table
    assert value(store, "contingency_test", "Cases", {**mh, "report": "ci_lower"}) == pytest.approx(woolf_lo, rel=1e-9)
    # CMH without correction: (sum a - sum E[a])^2 / sum Var[a], with E[a] = 10*9/20 and Var[a] = 10*10*9*11/(20^2*19)
    var_a = 10 * 10 * 9 * 11 / (20 ** 2 * 19)
    cmh = (12 - 2 * 4.5) ** 2 / (2 * var_a)
    assert value(store, "contingency_test", "Cases", {**mh, "correction": False, "report": "statistic"}) == pytest.approx(cmh, rel=1e-9)
    assert value(store, "contingency_test", "Cases", {**mh, "correction": False, "report": "p_value"}) == pytest.approx(stats.chi2.sf(cmh, 1))
    corrected = (abs(12 - 9) - 0.5) ** 2 / (2 * var_a)
    assert value(store, "contingency_test", "Cases", {**mh, "report": "statistic"}) == pytest.approx(corrected, rel=1e-9)
    # one row per stratum leaves no stratum with two rows: the estimate is undefined, not zero
    assert "0 or infinite" in failure(store, "contingency_test", "Cases", {**mh, "strata_column": "Row", "report": "odds_ratio"})


def test_ols_with_a_categorical_predictor_gives_mean_differences_and_the_anova_f(store):
    arms = {"outcome": "Value", "predictor": "Arm", "categorical": ["Arm"], "level": "C"}
    assert value(store, "linear_regression", "Arms", arms) == pytest.approx(6.0)
    assert value(store, "linear_regression", "Arms", {**arms, "level": "B"}) == pytest.approx(3.0)
    assert value(store, "linear_regression", "Arms", {**arms, "report": "f_statistic"}) == pytest.approx(6.2)
    assert value(store, "linear_regression", "Arms", {**arms, "report": "f_statistic", "f_type": "drop"}) == pytest.approx(6.2)
    assert value(store, "linear_regression", "Arms", {**arms, "report": "f_p_value"}) == pytest.approx(stats.f.sf(6.2, 2, 6))
    assert "set `level`" in failure(store, "linear_regression", "Arms", {"outcome": "Value", "predictor": "Arm", "categorical": ["Arm"]})
    # a confidence interval brackets the coefficient with the t quantile on n-k df
    lo = value(store, "linear_regression", "Arms", {**arms, "report": "ci_lower"})
    hi = value(store, "linear_regression", "Arms", {**arms, "report": "ci_upper"})
    assert (lo + hi) / 2 == pytest.approx(6.0)


def test_ancova_interaction_f_tests_agree_where_they_must(store):
    m = {"outcome": "Value", "predictor": "X", "covariates": ["Arm"], "categorical": ["Arm"], "interactions": [["X", "Arm"]]}
    seq = value(store, "linear_regression", "Arms", {**m, "report": "f_statistic", "test_term": "X:Arm"})
    drop = value(store, "linear_regression", "Arms", {**m, "report": "f_statistic", "test_term": "X:Arm", "f_type": "drop"})
    assert seq == pytest.approx(drop, rel=1e-9)  # the last term: sequential and drop tests coincide
    # a single numeric term tested by dropping it: F = t^2
    plain = {"outcome": "Value", "predictor": "X", "covariates": ["Arm"], "categorical": ["Arm"]}
    t = value(store, "linear_regression", "Arms", {**plain, "report": "t_statistic"})
    assert value(store, "linear_regression", "Arms", {**plain, "report": "f_statistic", "f_type": "drop"}) == pytest.approx(t * t)


def test_a_failed_model_estimate_is_never_a_contradiction_on_its_own():
    from reviewer.adjudication.uncertainty import model_based

    def s(op, params):
        return SIRTestSpec(test_id="T001", claim_id=1, operation=op, input_evidence=[anchor("Cases")], method_evidence=[P1],
                           parameters=params)
    assert model_based(s("logistic_regression", LOGIT))
    assert model_based(s("linear_regression", {"outcome": "Value", "predictor": "X", "covariates": ["Arm"]}))
    assert model_based(s("contingency_test", {"row_column": "Exposed", "col_column": "Event", "strata_column": "Site",
                                              "method": "mantel_haenszel"}))
    assert not model_based(s("linear_regression", {"outcome": "Value", "predictor": "X"}))  # a simple slope still counts
    assert not model_based(s("contingency_test", {"row_column": "Exposed", "col_column": "Event", "method": "chi2"}))


def test_multivariable_logistic_regression_matches_an_independent_likelihood_fit(store):
    data = np.array([[r[1], r[2], r[3], r[4] == "south", r[4] == "west"] for r in SHEETS["Logit"][3:] if r[1] is not None], dtype=float)
    y, X = data[:, 0], np.column_stack([np.ones(len(data)), data[:, 1:]])

    def nll(b):
        eta = X @ b
        return float(np.sum(np.logaddexp(0, eta) - y * eta))
    fit = optimize.minimize(nll, np.zeros(5), method="BFGS", options={"gtol": 1e-10})
    m = {"outcome": "Outcome", "predictor": "Dose", "covariates": ["Age", "Site"], "categorical": ["Site"]}
    assert value(store, "logistic_regression", "Logit", {**m, "report": "coefficient"}) == pytest.approx(fit.x[2], rel=1e-5)
    assert value(store, "logistic_regression", "Logit", m) == pytest.approx(math.exp(fit.x[2]), rel=1e-5)
    south = {**m, "predictor": "Site", "covariates": ["Age", "Dose"], "level": "south"}
    assert value(store, "logistic_regression", "Logit", south) == pytest.approx(math.exp(fit.x[3]), rel=1e-5)
    # Wald SE from the observed information at the optimum
    mu = 1 / (1 + np.exp(-X @ fit.x))
    se = np.sqrt(np.diag(np.linalg.inv((X * (mu * (1 - mu))[:, None]).T @ X)))
    assert value(store, "logistic_regression", "Logit", {**m, "report": "std_error"}) == pytest.approx(se[2], rel=1e-4)
    assert value(store, "logistic_regression", "Logit", {**m, "report": "n"}) == 240
    # the reference level changes the reported contrast, not the fit
    west_ref = {**south, "reference": {"Site": "west"}}
    assert value(store, "logistic_regression", "Logit", west_ref) == pytest.approx(math.exp(fit.x[3] - fit.x[4]), rel=1e-5)


def test_the_validator_rejects_model_levels_that_do_not_occur_in_their_column(store):
    # seen live: reference level 'mixed-anonymity' where the column says 'mixed-anonymous' failed at run time
    from reviewer.compiler.validation import SpecValidator

    def errors(op, sheet, params):
        s = SIRTestSpec(test_id="T001", claim_id=1, operation=op, input_evidence=[anchor(sheet)], method_evidence=[P1],
                        parameters=params, qualifier_policy="exclude_qualified")
        return SpecValidator(store, PID).validate(s)
    assert errors("logistic_regression", "Cases", LOGIT) == []
    assert errors("logistic_regression", "Cases", {"outcome": "Status", "event": "sick", "predictor": "Exposed",
                                                   "categorical": ["Exposed"]}) == []
    bad = errors("logistic_regression", "Cases", {**LOGIT, "reference": {"Exposed": "unexposed"}})
    assert len(bad) == 1 and "'unexposed'" in bad[0] and "never occur" in bad[0]
    assert errors("logistic_regression", "Cases", {"outcome": "Status", "event": "ill", "predictor": "Exposed"})
    assert errors("linear_regression", "Arms", {"outcome": "Value", "predictor": "Arm", "categorical": ["Arm"], "level": "D"})
    assert errors("contingency_test", "Cases", {"row_column": "Exposed", "col_column": "Event", "method": "chi2",
                                                "row_level": "maybe", "report": "odds_ratio"})
    assert errors("contingency_test", "Cases", {"row_column": "Exposed", "col_column": "Event", "strata_column": "Nowhere",
                                                "method": "mantel_haenszel"})
