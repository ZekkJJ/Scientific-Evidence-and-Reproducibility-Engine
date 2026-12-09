"""Lane A: trusted built-in operators.

Each operator is a small audited function over the Table type, with a strict parameter model
(unknown keys are rejected), so the SIR validator can check a test before it runs. Operators
are blind: they receive a SIRTestSpec, which never carries the paper's reported value, and they
return a number plus metadata. They never compare against the paper and never assign verdicts;
only execution/comparator.py does that.

Operators are column-agnostic: every column, filter and grouping comes from the test spec, so
an unseen paper needs no new code as long as its check fits one of these primitives.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import json
import math
import operator as _op
import statistics
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

import numpy as np
import pandas as pd
import scipy
from scipy import stats  # imported up front: a test's deadline never pays for module imports
from pydantic import BaseModel, ConfigDict, Field, model_validator

from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.tables import (
    canonical_number,
    QualifierPolicy,
    Table,
    TableError,
    cell_labels,
    row_mask,
    cell_value,
    load_table,
    norm_text,
    sheet_legend,
    to_numeric,
)
from reviewer.ingestion.table_loader import qualify

Scale = Literal["proportion", "percent", "count", "raw"]
AGGREGATIONS = ("pooled", "per_group", "median_of_groups", "mean_of_groups", "overall")

# ---------------------------------------------------------------- shared parameter models


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Filter(_Strict):
    column: str
    op: Literal["==", "!=", "in", "not_in", ">", ">=", "<", "<=", "contains", "not_blank"] = "=="
    value: Any = None

    @model_validator(mode="after")
    def _value_shape(self) -> "Filter":
        if self.op in ("in", "not_in") and not isinstance(self.value, list):
            raise ValueError(f"filter op {self.op!r} needs a list value")
        if self.op not in ("not_blank", "in", "not_in") and (self.value is None or isinstance(self.value, (list, dict))):
            raise ValueError(f"filter op {self.op!r} needs a single value")
        return self


class RowSelector(_Strict):
    column: str
    equals: Any


class ValueRef(_Strict):
    """One scalar input: a spreadsheet cell, one value looked up in a table, or a number stated in text.

    - cell:    {"anchor": "<paper>:<file>:<sheet>!E5"}
    - lookup:  {"anchor": "<table anchor>", "column": "...", "row": {"column": "...", "equals": "..."}}
    - literal: {"literal": 60, "anchor": "<page or line anchor where the number is printed>"}
    """

    anchor: str
    column: str | None = None
    row: RowSelector | None = None
    literal: float | None = None

    @model_validator(mode="before")
    @classmethod
    def _table_means_anchor(cls, data: Any) -> Any:
        # a lookup written as {"table": <table anchor>, "column": ..., "row": ...}: the same reference under another key
        if isinstance(data, dict) and "table" in data and "anchor" not in data:
            data = {("anchor" if k == "table" else k): v for k, v in data.items()}
        return data

    @model_validator(mode="after")
    def _one_kind(self) -> "ValueRef":
        if self.literal is not None and (self.column or self.row):
            raise ValueError("a literal ValueRef takes no column/row")
        if (self.column is None) != (self.row is None):
            raise ValueError("a table lookup needs both 'column' and 'row'")
        return self


class BinomialTestOpts(_Strict):
    null_proportion: float = Field(gt=0, lt=1)
    alternative: Literal["two-sided", "greater", "less"] = "two-sided"


class CIOpts(_Strict):
    level: float = Field(default=0.95, gt=0, lt=1)
    method: Literal["exact", "wilson", "wilsoncc"] = "exact"


# ---------------------------------------------------------------- operator parameter models


class CohortCountParams(_Strict):
    distinct: str | None = Field(default=None, description="count distinct values of this ID column instead of rows")


class GroupedRateParams(_Strict):
    event: list[Filter] = Field(min_length=1, description="rows counted as events, e.g. result == Positive")
    distinct: str | None = Field(default=None, description="count distinct IDs instead of rows")
    denominator: ValueRef | None = Field(default=None, description="override the pooled denominator")
    binomial_test: BinomialTestOpts | None = None
    confidence_interval: CIOpts | None = None
    report: Literal["rate", "p_value", "ci_low", "ci_high"] = "rate"


QUANTILE_STATS = ("q1", "q3", "iqr", "percentile")
# numpy `method` names; the conventions are recorded in every quantile receipt
QUANTILE_CONVENTIONS = {
    "linear": "numpy method='linear' (the numpy default): Hyndman-Fan type 7, as R quantile() default and Excel PERCENTILE.INC/QUARTILE.INC",
    "weibull": "numpy method='weibull': Hyndman-Fan type 6, as SPSS, Minitab and Excel PERCENTILE.EXC/QUARTILE.EXC",
}


class GroupedAggregateParams(_Strict):
    column: str
    statistic: Literal["mean", "median", "sum", "sd", "var", "min", "max", "count", "sem", "q1", "q3", "iqr", "percentile"]
    percentile: float | None = Field(default=None, ge=0, le=100, description="statistic 'percentile' only: which percentile (0-100)")
    quantile_method: Literal["linear", "weibull"] = Field(default="linear", description="interpolation for q1/q3/iqr/percentile")

    @model_validator(mode="after")
    def _quantile_fields(self) -> "GroupedAggregateParams":
        if (self.statistic == "percentile") != (self.percentile is not None):
            raise ValueError("statistic 'percentile' needs percentile (0-100); other statistics take no percentile")
        if self.quantile_method != "linear" and self.statistic not in QUANTILE_STATS:
            raise ValueError(f"quantile_method applies only to {QUANTILE_STATS}")
        return self


class Log2FoldChangeParams(_Strict):
    mode: Literal["rowwise", "group_means"] = "rowwise"
    numerator: str | None = Field(default=None, description="rowwise: numerator column")
    denominator: str | None = Field(default=None, description="rowwise: denominator column")
    key_column: str | None = Field(default=None, description="rowwise: column with row labels, e.g. gene names")
    select: RowSelector | None = Field(default=None, description="rowwise: compute one row only")
    value_column: str | None = Field(default=None, description="group_means: numeric column")
    group_column: str | None = None
    numerator_group: Any = None
    denominator_group: Any = None
    pseudocount: float = Field(default=0.0, ge=0)
    log_base: float = Field(default=2.0, gt=1)

    @model_validator(mode="after")
    def _mode_fields(self) -> "Log2FoldChangeParams":
        need = ("numerator", "denominator") if self.mode == "rowwise" else ("value_column", "group_column", "numerator_group", "denominator_group")
        missing = [k for k in need if getattr(self, k) is None]
        if missing:
            raise ValueError(f"mode {self.mode!r} needs {missing}")
        return self


class BinomialSEParams(_Strict):
    p: ValueRef | None = Field(default=None, description="observed proportion (or give k)")
    k: ValueRef | None = Field(default=None, description="event count (or give p)")
    n: ValueRef
    p_unit: Literal["proportion", "percent"] = "proportion"

    @model_validator(mode="after")
    def _p_or_k(self) -> "BinomialSEParams":
        if (self.p is None) == (self.k is None):
            raise ValueError("give exactly one of p or k")
        return self


class BinomialTestParams(_Strict):
    k: ValueRef
    n: ValueRef
    null_proportion: float = Field(gt=0, lt=1)
    alternative: Literal["two-sided", "greater", "less"] = "two-sided"


class ContingencyParams(_Strict):
    counts: list[list[ValueRef]] | None = Field(default=None, description="explicit table of counts")
    row_column: str | None = Field(default=None, description="or cross-tabulate two columns of the input table")
    col_column: str | None = None
    method: Literal["chi2", "fisher", "mantel_haenszel"]
    correction: bool = Field(default=True, description="Yates continuity correction (chi2 on 2x2, and the Mantel-Haenszel statistic)")
    alternative: Literal["two-sided", "less", "greater"] = "two-sided"
    strata_column: str | None = Field(default=None, description="mantel_haenszel: the column whose levels are the strata adjusted for")
    row_level: Any = Field(default=None, description="2x2 odds ratios: the row_column level counted as exposed (first row)")
    col_level: Any = Field(default=None, description="2x2 odds ratios: the col_column level counted as the outcome (first column)")
    ci_level: float = Field(default=0.95, gt=0, lt=1)
    report: Literal["p_value", "statistic", "odds_ratio", "ci_lower", "ci_upper"] = "p_value"

    @model_validator(mode="after")
    def _source(self) -> "ContingencyParams":
        if (self.counts is None) == (self.row_column is None):
            raise ValueError("give either counts or row_column/col_column")
        if self.row_column is not None and self.col_column is None:
            raise ValueError("cross-tabulation needs col_column")
        if self.method == "mantel_haenszel" and (self.row_column is None or self.strata_column is None):
            raise ValueError("mantel_haenszel needs row_column, col_column and strata_column")
        return self


class TwoGroupTestParams(_Strict):
    value_column: str
    group_column: str
    group_a: Any
    group_b: Any
    method: Literal["mannwhitneyu", "ttest_welch", "ttest_student"]
    alternative: Literal["two-sided", "less", "greater"] = "two-sided"
    report: Literal["p_value", "statistic", "difference_of_means", "difference_of_medians"] = "p_value"


class CorrelationParams(_Strict):
    x: str
    y: str
    method: Literal["pearson", "spearman"]
    report: Literal["r", "p_value"] = "r"


def _check_terms(p: Any) -> None:
    """Shared checks of a model's terms: distinct columns, categorical columns and interaction pairs among them."""
    names = [norm_text(c) for c in (p.outcome, p.predictor, *p.covariates)]
    if len(set(names)) != len(names):
        raise ValueError("outcome, predictor and covariates must be different columns")
    terms = set(names[1:])
    if any(norm_text(c) not in terms for c in p.categorical):
        raise ValueError("every categorical column must be the predictor or a covariate")
    if any(norm_text(k) not in {norm_text(c) for c in p.categorical} for k in p.reference):
        raise ValueError("reference levels are given only for categorical columns")
    for pair in p.interactions:
        if len(pair) != 2 or any(norm_text(c) not in terms for c in pair) or norm_text(pair[0]) == norm_text(pair[1]):
            raise ValueError("each interaction is a pair [a, b] of two different predictor/covariate columns")
    test_term = getattr(p, "test_term", None)
    if test_term is not None:
        parts = [norm_text(x) for x in test_term.replace("*", ":").split(":")]
        if len(parts) > 2 or any(x not in terms for x in parts):
            raise ValueError("test_term names the predictor, a covariate, or an interaction 'a:b' of the model")
        if len(parts) == 2 and not any({norm_text(a), norm_text(b)} == set(parts) for a, b in p.interactions):
            raise ValueError("test_term 'a:b' must be one of the model's interactions")


_CATEGORICAL = "predictor/covariate columns entered as categories: one 0/1 indicator per level except the reference"
_REFERENCE = "reference level of a categorical column (default: its first level in sorted order)"
_INTERACTIONS = "pairs [a, b] of predictor/covariate columns whose product terms enter the model"
_LEVEL = "categorical predictor: the level whose indicator is reported (needed when it has more than two levels)"
_TEST_TERM = "the term an F test drops: the predictor (default), a covariate, or an interaction 'a:b'"


class LinearRegressionParams(_Strict):
    outcome: str = Field(description="dependent-variable column")
    predictor: str = Field(description="the predictor whose coefficient / std_error / t_statistic / p_value is reported")
    covariates: list[str] = Field(default_factory=list, description="other predictor columns held fixed in the same model")
    categorical: list[str] = Field(default_factory=list, description=_CATEGORICAL)
    reference: dict[str, Any] = Field(default_factory=dict, description=_REFERENCE)
    interactions: list[list[str]] = Field(default_factory=list, description=_INTERACTIONS)
    level: Any = Field(default=None, description=_LEVEL)
    intercept: bool = True
    se_type: Literal["classical", "hc1"] = Field(default="classical", description="hc1 = heteroskedasticity-robust (White, n/(n-k) scaled)")
    ci_level: float = Field(default=0.95, gt=0, lt=1)
    test_term: str | None = Field(default=None, description=_TEST_TERM)
    f_type: Literal["sequential", "drop"] = Field(
        default="sequential", description="sequential = R anova() (terms added in order: predictor, covariates, interactions); "
                                          "drop = the model without the term against the full model")
    report: Literal["coefficient", "std_error", "t_statistic", "p_value", "ci_lower", "ci_upper", "f_statistic", "f_p_value",
                    "intercept", "r_squared", "adj_r_squared", "n"] = "coefficient"

    @model_validator(mode="after")
    def _distinct(self) -> "LinearRegressionParams":
        _check_terms(self)
        if self.report == "intercept" and not self.intercept:
            raise ValueError("report 'intercept' needs intercept=true")
        if self.report in ("f_statistic", "f_p_value") and not self.intercept:
            raise ValueError("F tests need intercept=true")
        return self


class LogisticRegressionParams(_Strict):
    outcome: str = Field(description="binary outcome column: coded 0/1, or set `event` to the value counted as 1")
    event: Any = Field(default=None, description="outcome value counted as the event (1); every other non-empty value is 0")
    predictor: str = Field(description="the predictor whose odds ratio / coefficient / std_error / z_statistic / p_value is reported")
    covariates: list[str] = Field(default_factory=list, description="other predictor columns adjusted for in the same model")
    categorical: list[str] = Field(default_factory=list, description=_CATEGORICAL)
    reference: dict[str, Any] = Field(default_factory=dict, description=_REFERENCE)
    interactions: list[list[str]] = Field(default_factory=list, description=_INTERACTIONS)
    level: Any = Field(default=None, description=_LEVEL)
    ci_level: float = Field(default=0.95, gt=0, lt=1)
    report: Literal["odds_ratio", "or_ci_lower", "or_ci_upper", "coefficient", "std_error", "z_statistic", "p_value", "n"] = "odds_ratio"

    @model_validator(mode="after")
    def _distinct(self) -> "LogisticRegressionParams":
        _check_terms(self)
        return self


class ClassificationMetricsParams(_Strict):
    true_column: str = Field(description="column of true (reference) labels")
    predicted_column: str = Field(description="column of predicted labels")
    positive_label: Any = Field(description="label of the positive class; every other label counts as negative")
    report: Literal["accuracy", "precision", "recall", "sensitivity", "specificity", "npv", "f1", "balanced_accuracy",
                    "tp", "fp", "tn", "fn"] = "accuracy"

    @model_validator(mode="after")
    def _scalar_label(self) -> "ClassificationMetricsParams":
        if self.positive_label is None or isinstance(self.positive_label, (list, dict)) or norm_text(self.positive_label) == "":
            raise ValueError("positive_label must be a single non-blank label")
        return self


class PairedTestParams(_Strict):
    column_a: str = Field(description="first measurement of each row; differences are column_a - column_b")
    column_b: str
    method: Literal["ttest_paired", "wilcoxon"]
    alternative: Literal["two-sided", "less", "greater"] = "two-sided"
    report: Literal["p_value", "statistic", "mean_difference", "median_difference"] = "p_value"


class KGroupTestParams(_Strict):
    value_column: str
    group_column: str
    groups: list[Any] | None = Field(default=None, min_length=2, description="compare only these groups (default: every non-blank group)")
    method: Literal["anova", "kruskal"]
    report: Literal["p_value", "statistic"] = "p_value"


class SumParams(_Strict):
    column: str | None = None
    values: list[ValueRef] | None = None

    @model_validator(mode="after")
    def _one(self) -> "SumParams":
        if (self.column is None) == (self.values is None):
            raise ValueError("give either column or values")
        return self


class SignConsistencyParams(_Strict):
    column_a: str
    column_b: str | None = None
    label_column: str | None = None
    positive_labels: list[str] = Field(default_factory=list)
    negative_labels: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one(self) -> "SignConsistencyParams":
        if (self.column_b is None) == (self.label_column is None):
            raise ValueError("compare column_a with either column_b or label_column")
        if self.label_column and not (self.positive_labels and self.negative_labels):
            raise ValueError("label comparison needs positive_labels and negative_labels")
        return self


class LookupParams(_Strict):
    value: ValueRef


class FormulaParams(_Strict):
    expression: str = Field(min_length=1, max_length=400)
    variables: dict[str, ValueRef] = Field(min_length=1)
    scale: Scale = Field(default="raw", description="unit of the result: proportion (0-1), percent, count or raw")


class CodeParams(_Strict):
    code: str = Field(min_length=1, max_length=4000, description="script that assigns one computed number to `result`")
    scale: Scale = Field(default="raw", description="unit of the result: proportion (0-1), percent, count or raw")
    report: str | None = Field(default=None, max_length=120, description="what the number is (a mean, a coefficient, a p-value)")


# ---------------------------------------------------------------- execution context


@dataclass
class OpResult:
    value: Any
    scale: Scale = "raw"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class OpContext:
    store: EvidenceStore
    spec: SIRTestSpec
    _tables: dict[str, Table] = field(default_factory=dict)
    qualifier_counts: dict[str, dict[str, int]] = field(default_factory=dict)
    anchors_used: list[str] = field(default_factory=list)

    @property
    def policy(self) -> QualifierPolicy | None:
        return self.spec.qualifier_policy  # type: ignore[return-value]

    def table(self, anchor: str | None = None) -> Table:
        anchor = anchor or self.spec.input_evidence[0]
        if anchor not in self._tables:
            self._tables[anchor] = load_table(self.store, anchor)
            self._use(anchor)
        return self._tables[anchor]

    def _use(self, anchor: str) -> None:
        if anchor not in self.anchors_used:
            self.anchors_used.append(anchor)

    def count(self, label: str, counts: dict[str, int]) -> None:
        bucket = self.qualifier_counts.setdefault(label, {})
        for k, v in counts.items():
            bucket[k] = bucket.get(k, 0) + v

    def numeric(self, table: Table, column: str, mask: np.ndarray | None = None) -> np.ndarray:
        """Full-length float array; only rows in `mask` are converted, counted and policy-checked (others NaN)."""
        s = table.series(column)
        if mask is None:
            values, counts = to_numeric(s, table.legend, self.policy)
        else:
            values = np.full(len(s), np.nan)
            sub, counts = to_numeric(s[mask], table.legend, self.policy)
            values[mask] = sub
        self.count(table.resolve(column).label(), counts)
        return values

    def population(self, table: Table) -> np.ndarray:
        filters = [Filter.model_validate(f) for f in self.spec.population.get("filters", [])]
        return self.mask(table, filters)

    def mask(self, table: Table, filters: list[Filter]) -> np.ndarray:
        mask = np.ones(len(table.df), dtype=bool)
        for f in filters:
            mask &= _filter_mask(self, table, f)
        return mask

    def groups(self, table: Table, mask: np.ndarray) -> list[tuple[str, np.ndarray]]:
        if not self.spec.group_by:
            return []
        keys = [table.series(g).map(_display) for g in self.spec.group_by]
        combo = keys[0] if len(keys) == 1 else pd.Series([" | ".join(t) for t in zip(*keys)], index=keys[0].index)
        out = []
        for label in sorted(set(combo[mask].tolist())):
            if label == "":
                continue
            out.append((label, mask & (combo == label).to_numpy()))
        return out

    def value(self, ref: ValueRef, label: str) -> float:
        self._use(ref.anchor)
        if ref.literal is not None:
            return float(ref.literal)
        if ref.column is not None:
            table = self.table(ref.anchor)
            sel = pd.Series(row_mask(table.series(ref.row.column), ref.row.equals))
            hits = int(sel.sum())
            if hits != 1:
                raise TableError(f"row selector {ref.row.column}={ref.row.equals!r} matched {hits} rows in {ref.anchor}, need exactly 1")
            values, counts = to_numeric(table.series(ref.column)[sel.to_numpy()], table.legend, self.policy)
            self.count(f"{label} ({table.resolve(ref.column).label()})", counts)
            v = values[0]
        else:
            raw, _ = cell_value(self.store, ref.anchor)
            num, q = qualify(raw, sheet_legend(self.store, ref.anchor))
            self.count(f"{label} ({ref.anchor})", {q or "text": 1})
            if q is None or num is None:
                raise TableError(f"cell {ref.anchor} holds {raw!r}, not a number")
            if q != "exact" and self.policy != "use_reported_limit":
                if self.policy == "exclude_qualified" or self.policy is None:
                    raise TableError(f"cell {ref.anchor} is qualified ({q}: {raw!r}); set qualifier_policy 'use_reported_limit' to use it")
                raise TableError(f"qualified value {raw!r} under 'fail_on_qualified'")
            v = num
        if v != v:
            raise TableError(f"{label}: no numeric value at {ref.anchor}")
        return float(v)


def _display(v: Any) -> str:
    if v is None or (isinstance(v, float) and v != v):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    text = str(v).strip()
    return canonical_number(text) or text


def _filter_mask(ctx: OpContext, table: Table, f: Filter) -> np.ndarray:
    s = table.series(f.column)
    if f.op == "not_blank":
        return s.map(norm_text).ne("").to_numpy()
    if f.op in (">", ">=", "<", "<="):
        values, counts = to_numeric(s, table.legend, ctx.policy or "exclude_qualified")
        ctx.count(f"filter {table.resolve(f.column).label()}", counts)
        cmp = {">": _op.gt, ">=": _op.ge, "<": _op.lt, "<=": _op.le}[f.op]
        with np.errstate(invalid="ignore"):
            return np.asarray(cmp(values, float(f.value))) & ~np.isnan(values)
    text = s.map(norm_text)
    if f.op == "contains":
        return text.str.contains(norm_text(f.value), regex=False).to_numpy()
    if f.op in ("in", "not_in"):
        wanted = {norm_text(v) for v in f.value}
        hit = text.isin(wanted).to_numpy()
        return hit if f.op == "in" else ~hit
    hit = (text == norm_text(f.value)).to_numpy()
    return hit if f.op == "==" else ~hit


def _scipy(function: str, **params: Any) -> dict[str, Any]:
    return {"function": function, "scipy_version": scipy.__version__, **params}


def _count(table: Table, mask: np.ndarray, distinct: str | None) -> int:
    if distinct is None:
        return int(mask.sum())
    ids = table.series(distinct)[mask].map(norm_text)
    return int(ids[ids != ""].nunique())


def _clean(v: float) -> float | None:
    return None if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)


# ---------------------------------------------------------------- operators


def op_cohort_count(ctx: OpContext, p: CohortCountParams) -> OpResult:
    table = ctx.table()
    mask = ctx.population(table)
    groups = ctx.groups(table, mask)
    meta: dict[str, Any] = {"n_rows_in_population": int(mask.sum()), "distinct": p.distinct}
    if groups:
        per = {g: _count(table, m, p.distinct) for g, m in groups}
        meta["per_group"] = per
        if ctx.spec.aggregation in ("", "per_group"):
            return OpResult(per, "count", meta)
    return OpResult(_count(table, mask, p.distinct), "count", meta)


def op_grouped_rate(ctx: OpContext, p: GroupedRateParams) -> OpResult:
    table = ctx.table()
    pop = ctx.population(table)
    event = pop & ctx.mask(table, list(p.event))
    agg = ctx.spec.aggregation or ("per_group" if ctx.spec.group_by else "pooled")
    per_group = {}
    for label, gmask in ctx.groups(table, pop):
        n = _count(table, gmask, p.distinct)
        k = _count(table, event & gmask, p.distinct)
        per_group[label] = {"k": k, "n": n, "rate": k / n if n else None}
    k_all = _count(table, event, p.distinct)
    n_all = _count(table, pop, p.distinct)
    if p.denominator is not None:
        n_all = int(round(ctx.value(p.denominator, "denominator")))
    meta: dict[str, Any] = {"aggregation": agg, "pooled": {"k": k_all, "n": n_all, "rate": k_all / n_all if n_all else None},
                            "per_group": per_group, "distinct": p.distinct, "denominator_given": p.denominator is not None}
    if p.denominator is None:
        # rows with no recorded value in a column the event reads count as non-events above; the complete-case rate
        # (those rows out of the denominator) is reported beside it, for the comparator to weigh
        recorded = np.ones(len(table.df), dtype=bool)
        for f in p.event:
            if f.op != "not_blank":
                recorded &= (table.series(f.column).map(norm_text) != "").to_numpy()
        n_known = _count(table, pop & recorded, p.distinct)
        if 0 < n_known < n_all:
            k_known = _count(table, event & recorded, p.distinct)
            meta["pooled_complete_cases"] = {"k": k_known, "n": n_known, "rate": k_known / n_known}
    rates = [g["rate"] for g in per_group.values() if g["rate"] is not None]
    if agg == "per_group":
        if not per_group:
            raise TableError("aggregation 'per_group' needs group_by")
        value: Any = {g: v["rate"] for g, v in per_group.items()}
    elif agg == "median_of_groups":
        if not rates:
            raise TableError("no non-empty groups to take a median over")
        value = float(statistics.median(rates))
        meta["n_groups"] = len(rates)
    elif agg == "mean_of_groups":
        if not rates:
            raise TableError("no non-empty groups to average")
        value = float(statistics.fmean(rates))
        meta["n_groups"] = len(rates)
    else:
        if n_all == 0:
            raise TableError("the population is empty")
        value = k_all / n_all
    if p.binomial_test or p.confidence_interval:
        if n_all == 0 or k_all > n_all:
            raise TableError(f"cannot run a binomial test on k={k_all}, n={n_all}")
        null = p.binomial_test.null_proportion if p.binomial_test else 0.5
        alt = p.binomial_test.alternative if p.binomial_test else "two-sided"
        res = stats.binomtest(k_all, n_all, p=null, alternative=alt)
        if p.binomial_test:
            meta["binomial_test"] = _scipy("scipy.stats.binomtest", k=k_all, n=n_all, p=null, alternative=alt, pvalue=float(res.pvalue))
        if p.confidence_interval:
            ci = res.proportion_ci(confidence_level=p.confidence_interval.level, method=p.confidence_interval.method)
            meta["confidence_interval"] = _scipy("BinomTestResult.proportion_ci", confidence_level=p.confidence_interval.level,
                                                 method=p.confidence_interval.method, low=float(ci.low), high=float(ci.high))
    if p.report == "p_value":
        if "binomial_test" not in meta:
            raise TableError("report 'p_value' needs binomial_test options")
        return OpResult(meta["binomial_test"]["pvalue"], "raw", meta)
    if p.report in ("ci_low", "ci_high"):
        if "confidence_interval" not in meta:
            raise TableError(f"report {p.report!r} needs confidence_interval options")
        return OpResult(meta["confidence_interval"]["low" if p.report == "ci_low" else "high"], "proportion", meta)
    return OpResult(value, "proportion", meta)


_STATS: dict[str, Callable[[np.ndarray], float]] = {
    "mean": lambda a: float(np.mean(a)),
    "median": lambda a: float(np.median(a)),
    "sum": lambda a: float(np.sum(a)),
    "sd": lambda a: float(np.std(a, ddof=1)),
    "var": lambda a: float(np.var(a, ddof=1)),
    "min": lambda a: float(np.min(a)),
    "max": lambda a: float(np.max(a)),
    "count": lambda a: float(len(a)),
    "sem": lambda a: float(np.std(a, ddof=1) / math.sqrt(len(a))),
}


def _quantile_percentiles(p: GroupedAggregateParams) -> list[float]:
    return {"q1": [25.0], "q3": [75.0], "iqr": [25.0, 75.0]}.get(p.statistic, [p.percentile])


def _quantile_fn(p: GroupedAggregateParams) -> Callable[[np.ndarray], float]:
    pcts = _quantile_percentiles(p)

    def fn(a: np.ndarray) -> float:
        q = [float(np.percentile(a, pct, method=p.quantile_method)) for pct in pcts]
        return q[1] - q[0] if p.statistic == "iqr" else q[0]

    return fn


def op_grouped_aggregate(ctx: OpContext, p: GroupedAggregateParams) -> OpResult:
    table = ctx.table()
    pop = ctx.population(table)
    values = ctx.numeric(table, p.column, pop)
    quantile = p.statistic in QUANTILE_STATS
    fn = _quantile_fn(p) if quantile else _STATS[p.statistic]

    def stat(mask: np.ndarray) -> float | None:
        a = values[mask & ~np.isnan(values)]
        if len(a) == 0 or (p.statistic in ("sd", "var", "sem") and len(a) < 2):
            return None
        return fn(a)

    agg = ctx.spec.aggregation or ("per_group" if ctx.spec.group_by else "overall")
    per = {g: {"value": stat(m), "n": int((m & ~np.isnan(values)).sum())} for g, m in ctx.groups(table, pop)}
    meta: dict[str, Any] = {"statistic": p.statistic, "aggregation": agg, "per_group": per,
                            "n_used": int((pop & ~np.isnan(values)).sum()), "ddof": 1 if p.statistic in ("sd", "var", "sem") else None}
    if quantile:
        meta["quantile"] = {"percentiles": _quantile_percentiles(p), "method": p.quantile_method,
                            "convention": QUANTILE_CONVENTIONS[p.quantile_method], "numpy_version": np.__version__}
    if agg == "per_group":
        if not per:
            raise TableError("aggregation 'per_group' needs group_by")
        return OpResult({g: v["value"] for g, v in per.items()}, "raw", meta)
    if agg in ("median_of_groups", "mean_of_groups"):
        vals = [v["value"] for v in per.values() if v["value"] is not None]
        if not vals:
            raise TableError("no non-empty groups")
        return OpResult(float(statistics.median(vals) if agg == "median_of_groups" else statistics.fmean(vals)), "raw", meta)
    mask = pop
    if p.statistic in ("sum", "mean"):
        # a column of blocks that each end in their own subtotal ('I', 'II', 'III', then 'I-III') counts every unit
        # twice; the subtotal rows are left out, and the figure with them stays in the metadata
        rows = np.flatnonzero(pop & ~np.isnan(values))
        totals = subtotal_positions(values[rows].tolist())
        if totals:
            mask = pop.copy()
            mask[rows[totals]] = False
            meta["subtotal_rows_excluded"] = [int(np.asarray(table.row_numbers)[r]) for r in rows[totals]]
            meta[f"{p.statistic}_with_subtotals"] = stat(pop)
            meta["n_used"] = int((mask & ~np.isnan(values)).sum())
    v = stat(mask)
    if v is None:
        raise TableError(f"no usable values in column {p.column!r} for the population")
    return OpResult(v, "raw", meta)


def op_log2_fold_change(ctx: OpContext, p: Log2FoldChangeParams) -> OpResult:
    table = ctx.table()
    pop = ctx.population(table)
    log = lambda x: np.log(x) / np.log(p.log_base)  # noqa: E731
    meta: dict[str, Any] = {"mode": p.mode, "pseudocount": p.pseudocount, "log_base": p.log_base}
    if p.mode == "group_means":
        values = ctx.numeric(table, p.value_column, pop)
        grp = table.series(p.group_column).map(norm_text).to_numpy()
        a = values[pop & (grp == norm_text(p.numerator_group)) & ~np.isnan(values)]
        b = values[pop & (grp == norm_text(p.denominator_group)) & ~np.isnan(values)]
        if len(a) == 0 or len(b) == 0:
            raise TableError("a comparison group is empty")
        ma, mb = float(np.mean(a)) + p.pseudocount, float(np.mean(b)) + p.pseudocount
        if ma <= 0 or mb <= 0:
            raise TableError("group means must be positive for a log ratio")
        meta.update({"numerator_mean": ma, "denominator_mean": mb, "n_numerator": len(a), "n_denominator": len(b)})
        return OpResult(float(log(ma / mb)), "raw", meta)
    num = ctx.numeric(table, p.numerator, pop) + p.pseudocount
    den = ctx.numeric(table, p.denominator, pop) + p.pseudocount
    meta["numerator_column"] = table.resolve(p.numerator).label()
    meta["denominator_column"] = table.resolve(p.denominator).label()
    with np.errstate(divide="ignore", invalid="ignore"):
        ok = pop & (num > 0) & (den > 0)
        fc = np.where(ok, log(np.where(ok, num, 1.0) / np.where(ok, den, 1.0)), np.nan)
    meta["n_rows"] = int(pop.sum())
    meta["n_valid"] = int(ok.sum())
    if p.select is not None:
        sel = row_mask(table.series(p.select.column), p.select.equals)
        hits = np.flatnonzero(sel & pop)
        if len(hits) != 1:
            raise TableError(f"select {p.select.column}={p.select.equals!r} matched {len(hits)} rows, need exactly 1")
        v = fc[hits[0]]
        if v != v:
            raise TableError("selected row has a non-positive or missing value")
        meta["row_number"] = table.row_numbers[hits[0]]
        return OpResult(float(v), "raw", meta)
    idx = np.flatnonzero(pop)
    vector: dict[str, Any] = {"row_numbers": [table.row_numbers[i] for i in idx], "values": [_clean(fc[i]) for i in idx]}
    if p.key_column:
        vector["keys"] = [_display(v) for v in table.series(p.key_column).to_numpy()[idx]]
    return OpResult(vector, "raw", meta)


def op_binomial_se(ctx: OpContext, p: BinomialSEParams) -> OpResult:
    n = ctx.value(p.n, "n")
    if n <= 0:
        raise TableError("n must be positive")
    if p.k is not None:
        prop = ctx.value(p.k, "k") / n
    else:
        prop = ctx.value(p.p, "p") / (100.0 if p.p_unit == "percent" else 1.0)
    if not 0 <= prop <= 1:
        raise TableError(f"proportion {prop} is outside [0, 1]")
    se = math.sqrt(prop * (1 - prop) / n)
    scale: Scale = "percent" if (p.p is not None and p.p_unit == "percent") else "proportion"
    value = se * 100 if scale == "percent" else se
    return OpResult(value, scale, {"formula": "sqrt(p*(1-p)/n)", "p": prop, "n": n})


def op_binomial_test(ctx: OpContext, p: BinomialTestParams) -> OpResult:
    k, n = ctx.value(p.k, "k"), ctx.value(p.n, "n")
    if not (float(k).is_integer() and float(n).is_integer()) or k > n or n <= 0:
        raise TableError(f"binomial test needs integer counts with k <= n, got k={k}, n={n}")
    res = stats.binomtest(int(k), int(n), p=p.null_proportion, alternative=p.alternative)
    meta = {"test": _scipy("scipy.stats.binomtest", k=int(k), n=int(n), p=p.null_proportion, alternative=p.alternative)}
    return OpResult(float(res.pvalue), "raw", meta)


def _first(values: list[str], level: Any) -> list[str]:
    """Levels with `level` (when given) moved first: the exposed row or the outcome column of a 2x2 odds ratio."""
    if level is None:
        return values
    want = _display(level)
    if want not in values:
        raise TableError(f"level {level!r} does not occur; levels: {values[:12]}")
    return [want] + [v for v in values if v != want]


def _mantel_haenszel(ctx: OpContext, p: ContingencyParams) -> OpResult:
    """Mantel-Haenszel common odds ratio over strata, its Robins-Breslow-Greenland confidence interval, and the
    Cochran-Mantel-Haenszel chi-square test (1 df)."""
    t = ctx.table()
    pop = ctx.population(t)
    rows = t.series(p.row_column)[pop].map(_display).to_numpy(dtype=object)
    cols = t.series(p.col_column)[pop].map(_display).to_numpy(dtype=object)
    strata = t.series(p.strata_column)[pop].map(_display).to_numpy(dtype=object)
    keep = (rows != "") & (cols != "") & (strata != "")
    rows, cols, strata = rows[keep], cols[keep], strata[keep]
    rlev = _first(sorted(set(rows), key=_level_key), p.row_level)
    clev = _first(sorted(set(cols), key=_level_key), p.col_level)
    if len(rlev) != 2 or len(clev) != 2:
        raise TableError(f"Mantel-Haenszel needs two row and two column levels, got rows {rlev[:6]} and columns {clev[:6]}")
    R = S = PR = PSQR = QS = sum_a = sum_ea = sum_va = 0.0
    per = []
    for s in sorted(set(strata), key=_level_key):
        m = strata == s
        exp_, out_ = rows[m] == rlev[0], cols[m] == clev[0]
        a, b = float(np.sum(exp_ & out_)), float(np.sum(exp_ & ~out_))
        c, d = float(np.sum(~exp_ & out_)), float(np.sum(~exp_ & ~out_))
        n = a + b + c + d
        per.append({"stratum": s, "table": [[a, b], [c, d]]})
        if n < 2:
            continue
        r_i, s_i, p_i, q_i = a * d / n, b * c / n, (a + d) / n, (b + c) / n
        R, S = R + r_i, S + s_i
        PR, PSQR, QS = PR + p_i * r_i, PSQR + p_i * s_i + q_i * r_i, QS + q_i * s_i
        sum_a += a
        sum_ea += (a + b) * (a + c) / n
        sum_va += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
    if R == 0 or S == 0:
        raise TableError("the Mantel-Haenszel odds ratio is 0 or infinite (an empty cell in every stratum)")
    or_mh = R / S
    var_log = PR / (2 * R * R) + PSQR / (2 * R * S) + QS / (2 * S * S)
    zcrit = float(stats.norm.ppf((1 + p.ci_level) / 2))
    lo, hi = or_mh * math.exp(-zcrit * math.sqrt(var_log)), or_mh * math.exp(zcrit * math.sqrt(var_log))
    dev = max(abs(sum_a - sum_ea) - (0.5 if p.correction else 0.0), 0.0)
    stat = dev * dev / sum_va if sum_va > 0 else float("nan")
    pval = float(stats.chi2.sf(stat, 1))
    meta = {"method": "Mantel-Haenszel common odds ratio; Robins-Breslow-Greenland CI; Cochran-Mantel-Haenszel test",
            "exposed_row": rlev[0], "outcome_column": clev[0], "strata": per, "odds_ratio": or_mh, "ci": [lo, hi],
            "ci_level": p.ci_level, "statistic": stat, "p_value": pval, "continuity_correction": p.correction}
    out = {"odds_ratio": or_mh, "ci_lower": lo, "ci_upper": hi, "statistic": stat, "p_value": pval}[p.report]
    return OpResult(float(out), "raw", meta)


def op_contingency_test(ctx: OpContext, p: ContingencyParams) -> OpResult:
    if p.method == "mantel_haenszel":
        return _mantel_haenszel(ctx, p)
    if p.counts is not None:
        table_counts = np.array([[ctx.value(v, f"count[{i}][{j}]") for j, v in enumerate(row)] for i, row in enumerate(p.counts)], dtype=float)
        labels: dict[str, Any] = {}
    else:
        t = ctx.table()
        pop = ctx.population(t)
        rows = t.series(p.row_column)[pop].map(_display)
        cols = t.series(p.col_column)[pop].map(_display)
        keep = (rows != "") & (cols != "")
        ct = pd.crosstab(rows[keep], cols[keep])
        ct = ct.reindex(index=_first([str(x) for x in ct.index], p.row_level),
                        columns=_first([str(x) for x in ct.columns], p.col_level))
        table_counts = ct.to_numpy(dtype=float)
        labels = {"rows": [str(x) for x in ct.index], "columns": [str(x) for x in ct.columns]}
    if table_counts.ndim != 2 or min(table_counts.shape) < 2:
        raise TableError(f"contingency table must be at least 2x2, got shape {table_counts.shape}")
    meta: dict[str, Any] = {"table": table_counts.tolist(), **labels}
    if p.report in ("ci_lower", "ci_upper"):
        if table_counts.shape != (2, 2):
            raise TableError("an odds-ratio confidence interval needs a 2x2 table")
        (a, b), (c, d) = table_counts
        if min(a, b, c, d) == 0:
            raise TableError("an empty cell: the Woolf confidence interval of the odds ratio is undefined")
        half = float(stats.norm.ppf((1 + p.ci_level) / 2)) * math.sqrt(1 / a + 1 / b + 1 / c + 1 / d)
        ratio = (a * d) / (b * c)
        lo, hi = ratio * math.exp(-half), ratio * math.exp(half)
        meta["odds_ratio_ci"] = {"method": "Woolf (logit)", "level": p.ci_level, "odds_ratio": ratio, "ci": [lo, hi]}
        return OpResult(float(lo if p.report == "ci_lower" else hi), "raw", meta)
    if p.method == "fisher":
        if table_counts.shape != (2, 2):
            raise TableError("Fisher's exact test is implemented for 2x2 tables only")
        res = stats.fisher_exact(table_counts, alternative=p.alternative)
        stat, pval = float(res.statistic), float(res.pvalue)
        meta["test"] = _scipy("scipy.stats.fisher_exact", alternative=p.alternative, odds_ratio=stat, pvalue=pval)
        out = {"p_value": pval, "statistic": stat, "odds_ratio": stat}[p.report]
    else:
        res = stats.chi2_contingency(table_counts, correction=p.correction)
        stat, pval = float(res.statistic), float(res.pvalue)
        meta["test"] = _scipy("scipy.stats.chi2_contingency", correction=p.correction, applies_correction=bool(p.correction and table_counts.shape == (2, 2)),
                              dof=int(res.dof), statistic=stat, pvalue=pval)
        if p.report == "odds_ratio":
            if table_counts.shape != (2, 2):
                raise TableError("odds ratio needs a 2x2 table")
            (a, b), (c, d) = table_counts
            out = (a * d) / (b * c) if b * c else float("inf")
        else:
            out = pval if p.report == "p_value" else stat
    return OpResult(float(out), "raw", meta)


def op_two_group_test(ctx: OpContext, p: TwoGroupTestParams) -> OpResult:
    t = ctx.table()
    pop = ctx.population(t)
    values = ctx.numeric(t, p.value_column, pop)
    grp = t.series(p.group_column).map(norm_text).to_numpy()
    a = values[pop & (grp == norm_text(p.group_a)) & ~np.isnan(values)]
    b = values[pop & (grp == norm_text(p.group_b)) & ~np.isnan(values)]
    if len(a) < 2 or len(b) < 2:
        raise TableError(f"groups too small: n_a={len(a)}, n_b={len(b)}")
    meta: dict[str, Any] = {"n_a": len(a), "n_b": len(b), "mean_a": float(np.mean(a)), "mean_b": float(np.mean(b)),
                            "median_a": float(np.median(a)), "median_b": float(np.median(b))}
    if p.method == "mannwhitneyu":
        res = stats.mannwhitneyu(a, b, alternative=p.alternative, use_continuity=True, method="auto")
        meta["test"] = _scipy("scipy.stats.mannwhitneyu", alternative=p.alternative, use_continuity=True, method="auto")
    else:
        equal_var = p.method == "ttest_student"
        res = stats.ttest_ind(a, b, equal_var=equal_var, alternative=p.alternative)
        meta["test"] = _scipy("scipy.stats.ttest_ind", equal_var=equal_var, alternative=p.alternative)
    meta["test"].update({"statistic": float(res.statistic), "pvalue": float(res.pvalue)})
    out = {"p_value": float(res.pvalue), "statistic": float(res.statistic),
           "difference_of_means": meta["mean_a"] - meta["mean_b"], "difference_of_medians": meta["median_a"] - meta["median_b"]}[p.report]
    return OpResult(out, "raw", meta)


def op_correlation(ctx: OpContext, p: CorrelationParams) -> OpResult:
    t = ctx.table()
    pop = ctx.population(t)
    x, y = ctx.numeric(t, p.x, pop), ctx.numeric(t, p.y, pop)
    ok = pop & ~np.isnan(x) & ~np.isnan(y)
    if ok.sum() < 3:
        raise TableError("fewer than 3 complete pairs")
    res = (stats.pearsonr if p.method == "pearson" else stats.spearmanr)(x[ok], y[ok])
    meta = {"n_pairs": int(ok.sum()), "test": _scipy(f"scipy.stats.{'pearsonr' if p.method == 'pearson' else 'spearmanr'}",
                                                      statistic=float(res.statistic), pvalue=float(res.pvalue))}
    return OpResult(float(res.statistic if p.report == "r" else res.pvalue), "raw", meta)


def _level_key(v: str) -> tuple:
    try:
        return (0, float(v), v)
    except ValueError:
        return (1, 0.0, v)


def model_terms(ctx: OpContext, t: Table, pop: np.ndarray, p: Any) -> dict[str, list[tuple[str, np.ndarray]]]:
    """Each model term (predictor, covariates, then interactions) -> its design columns as (label, full-length array).

    A numeric column is one column; a categorical one is one 0/1 indicator per level except the reference (treatment
    coding, as R and SPSS use by default); an interaction a:b is every product of a's columns with b's."""
    cats = {norm_text(c) for c in p.categorical}
    refs = {norm_text(k): _display(v) for k, v in p.reference.items()}
    terms: dict[str, list[tuple[str, np.ndarray]]] = {}
    for name in [p.predictor, *p.covariates]:
        label = t.resolve(name).label()
        if norm_text(name) in cats:
            disp = t.series(name).map(_display).to_numpy(dtype=object)
            levels = sorted({d for d, keep in zip(disp, pop) if keep and d != ""}, key=_level_key)
            if len(levels) < 2:
                raise TableError(f"categorical column {label!r} has fewer than two levels in the population")
            ref = refs.get(norm_text(name), levels[0])
            if ref not in levels:
                raise TableError(f"reference level {ref!r} does not occur in {label!r}; its levels: {levels[:12]}")
            missing = disp == ""
            terms[norm_text(name)] = [(f"{label}[{lev}]", np.where(missing, np.nan, (disp == lev).astype(float)))
                                      for lev in levels if lev != ref]
        else:
            col = ctx.numeric(t, name, pop)
            if not np.any(pop & ~np.isnan(col)):
                raise TableError(f"column {label!r} has no numeric values in the population; list it in `categorical` "
                                 f"if it holds categories")
            terms[norm_text(name)] = [(label, col)]
    for a, b in p.interactions:
        ta, tb = terms[norm_text(a)], terms[norm_text(b)]
        terms[f"{norm_text(a)}:{norm_text(b)}"] = [(f"{la}:{lb}", xa * xb) for la, xa in ta for lb, xb in tb]
    return terms


def _reported_index(terms: dict[str, list[tuple[str, np.ndarray]]], p: Any) -> int:
    """Position among all design columns (no intercept) of the predictor column whose estimate is reported."""
    keys = list(terms)
    start = sum(len(terms[k]) for k in keys[:keys.index(norm_text(p.predictor))])
    cols = terms[norm_text(p.predictor)]
    if len(cols) == 1:
        return start
    if p.level is None:
        raise TableError(f"the categorical predictor has {len(cols)} indicator columns ({[c for c, _ in cols][:8]}); "
                         f"set `level` to the level whose estimate is reported")
    hit = [i for i, (lab, _) in enumerate(cols) if lab.endswith(f"[{_display(p.level)}]")]
    if not hit:
        raise TableError(f"level {p.level!r} is the reference level or not a level of the predictor")
    return start + hit[0]


def _term_key(name: str) -> str:
    return ":".join(norm_text(x) for x in name.replace("*", ":").split(":"))


def _ssr(X: np.ndarray, Y: np.ndarray) -> float:
    beta = np.linalg.lstsq(X, Y, rcond=None)[0]
    e = Y - X @ beta
    return float(e @ e)


def op_linear_regression(ctx: OpContext, p: LinearRegressionParams) -> OpResult:
    """Ordinary least squares on the complete rows of the population (QR solve, no external model library), with
    categorical predictors (treatment coding), interaction terms, confidence intervals and F tests of a term."""
    t = ctx.table()
    pop = ctx.population(t)
    y = ctx.numeric(t, p.outcome, pop)
    if not np.any(pop & ~np.isnan(y)):
        raise TableError(f"column {t.resolve(p.outcome).label()!r} has no numeric values in the population; "
                         f"regression needs a numeric outcome")
    terms = model_terms(ctx, t, pop, p)
    design = [c for cols in terms.values() for c in cols]
    ok = pop & ~np.isnan(y)
    for _, col in design:
        ok &= ~np.isnan(col)
    n = int(ok.sum())
    X = np.column_stack(([np.ones(n)] if p.intercept else []) + [col[ok] for _, col in design])
    Y = y[ok]
    k = X.shape[1]
    df = n - k
    if df < 1:
        raise TableError(f"too few complete rows: n={n} for {k} coefficients (need n > {k})")
    rank = int(np.linalg.matrix_rank(X))
    if rank < k:
        raise TableError(f"the predictors are collinear (design matrix rank {rank} < {k} columns), "
                         f"e.g. a constant or duplicated predictor")
    q, r = np.linalg.qr(X)
    beta = np.linalg.solve(r, q.T @ Y)
    resid = Y - X @ beta
    ssr = float(resid @ resid)
    sst = float(((Y - Y.mean()) ** 2).sum()) if p.intercept else float(Y @ Y)
    if sst == 0:
        raise TableError("the outcome is constant (all zero without an intercept) in the analysed rows; regression statistics are undefined")
    r_inv = np.linalg.inv(r)
    xtx_inv = r_inv @ r_inv.T
    if p.se_type == "classical":
        cov = ssr / df * xtx_inv
    else:  # HC1: (X'X)^-1 X' diag(e^2) X (X'X)^-1 * n/(n-k)
        cov = n / df * (xtx_inv @ ((X * (resid ** 2)[:, None]).T @ X) @ xtx_inv)
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    exact_fit = ssr <= 1e-20 * sst
    with np.errstate(divide="ignore", invalid="ignore"):
        tvals = beta / se
    pvals = 2 * stats.t.sf(np.abs(tvals), df)
    r2 = 1 - ssr / sst
    adj = 1 - (1 - r2) * (n - int(p.intercept)) / df
    labels = (["(intercept)"] if p.intercept else []) + [lab for lab, _ in design]
    i = int(p.intercept) + _reported_index(terms, p)
    tcrit = float(stats.t.ppf((1 + p.ci_level) / 2, df))
    coefs = {lab: {"coefficient": float(beta[j]), "std_error": _clean(float(se[j])), "t_statistic": _clean(float(tvals[j])),
                   "p_value": _clean(float(pvals[j]))} for j, lab in enumerate(labels)}
    meta: dict[str, Any] = {
        "method": "ordinary least squares (numpy QR)", "outcome": t.resolve(p.outcome).label(), "predictor": labels[i],
        "covariates": [lab for j, lab in enumerate(labels) if j != i and lab != "(intercept)"], "intercept": p.intercept,
        "se_type": p.se_type, "n": n, "categorical": list(p.categorical), "interactions": [list(x) for x in p.interactions],
        "ci_level": p.ci_level, "ci": [float(beta[i] - tcrit * se[i]), float(beta[i] + tcrit * se[i])],
        "n_rows_in_population": int(pop.sum()), "n_dropped_incomplete": int(pop.sum()) - n, "df_resid": df,
        "coefficients": coefs, "r_squared": r2, "adj_r_squared": adj, "residual_std_error": math.sqrt(ssr / df),
        "r_squared_definition": "centered: 1 - SSR/sum((y - mean y)^2)" if p.intercept
        else "uncentered (no intercept): 1 - SSR/sum(y^2), as R and statsmodels report",
        "p_value_definition": f"two-sided, Student t with {df} df", "numpy_version": np.__version__, "scipy_version": scipy.__version__,
    }
    if p.report in ("std_error", "t_statistic", "p_value", "ci_lower", "ci_upper", "f_statistic", "f_p_value") and exact_fit:
        raise TableError("the fit is exact (zero residuals): standard errors are zero, so std_error, t, p and F are undefined")
    if p.report == "n":
        return OpResult(n, "count", meta)
    if p.report in ("f_statistic", "f_p_value"):
        key = _term_key(p.test_term or p.predictor)
        blocks, at = [], 1
        for name, cols in terms.items():
            blocks.append((name, list(range(at, at + len(cols)))))
            at += len(cols)
        pos = [b for b, (name, _) in enumerate(blocks) if name == key]
        if not pos:
            raise TableError(f"test_term {p.test_term!r} is not a term of the model")
        drop = blocks[pos[0]][1]
        if p.f_type == "drop":
            ssr_without = _ssr(np.delete(X, drop, axis=1), Y)
            ssr_with = ssr
        else:  # sequential: the terms before it, then with it; the residual mean square is the full model's
            before = [0] + [c for _, cols in blocks[:pos[0]] for c in cols]
            ssr_without = _ssr(X[:, before], Y)
            ssr_with = _ssr(X[:, before + drop], Y)
        q = len(drop)
        f_stat = ((ssr_without - ssr_with) / q) / (ssr / df)
        f_p = float(stats.f.sf(f_stat, q, df))
        meta["f_test"] = {"term": key, "type": p.f_type, "df_num": q, "df_den": df, "f_statistic": f_stat, "p_value": f_p,
                          "definition": "R anova() sequential sums of squares" if p.f_type == "sequential"
                          else "model without the term against the full model"}
        return OpResult(float(f_stat if p.report == "f_statistic" else f_p), "raw", meta)
    out = {"coefficient": beta[i], "std_error": se[i], "t_statistic": tvals[i], "p_value": pvals[i],
           "ci_lower": beta[i] - tcrit * se[i], "ci_upper": beta[i] + tcrit * se[i],
           "intercept": beta[0], "r_squared": r2, "adj_r_squared": adj}[p.report]
    return OpResult(float(out), "raw", meta)


def op_logistic_regression(ctx: OpContext, p: LogisticRegressionParams) -> OpResult:
    """Binary logistic regression by maximum likelihood (Newton-Raphson, no external model library) on the complete
    rows of the population: adjusted odds ratios with Wald confidence intervals and z tests, as R glm() and SPSS
    report them."""
    t = ctx.table()
    pop = ctx.population(t)
    label = t.resolve(p.outcome).label()
    if p.event is not None:
        disp = t.series(p.outcome).map(_display).to_numpy(dtype=object)
        event = _display(p.event)
        if not any(d == event for d, keep in zip(disp, pop) if keep):
            raise TableError(f"event value {p.event!r} does not occur in {label!r} in the population")
        y = np.where(disp == "", np.nan, (disp == event).astype(float))
    else:
        y = ctx.numeric(t, p.outcome, pop)
        found = set(np.unique(y[pop & ~np.isnan(y)]).tolist())
        if not found or not found <= {0.0, 1.0}:
            raise TableError(f"{label!r} is not coded 0/1 in the population (values {sorted(found)[:6]}); set `event` "
                             f"to the outcome value counted as 1")
    terms = model_terms(ctx, t, pop, p)
    design = [c for cols in terms.values() for c in cols]
    ok = pop & ~np.isnan(y)
    for _, col in design:
        ok &= ~np.isnan(col)
    n = int(ok.sum())
    X = np.column_stack([np.ones(n)] + [col[ok] for _, col in design])
    Y = y[ok]
    k = X.shape[1]
    if n <= k:
        raise TableError(f"too few complete rows: n={n} for {k} coefficients")
    if Y.min() == Y.max():
        raise TableError("the outcome takes only one value in the analysed rows")
    if int(np.linalg.matrix_rank(X)) < k:
        raise TableError("the predictors are collinear (a constant, duplicated or empty indicator column)")
    beta = np.zeros(k)
    converged = False
    for _ in range(100):
        mu = 1.0 / (1.0 + np.exp(-np.clip(X @ beta, -35, 35)))
        info = (X * (mu * (1 - mu))[:, None]).T @ X
        try:
            step = np.linalg.solve(info, X.T @ (Y - mu))
        except np.linalg.LinAlgError:
            raise TableError("the information matrix is singular (separation or collinearity)") from None
        beta = beta + step
        if float(np.max(np.abs(step))) < 1e-10:
            converged = True
            break
    if not converged or float(np.max(np.abs(beta))) > 25:
        raise TableError("the logistic model does not converge (complete or quasi-complete separation): the odds ratios "
                         "are not finite")
    mu = 1.0 / (1.0 + np.exp(-np.clip(X @ beta, -35, 35)))
    cov = np.linalg.inv((X * (mu * (1 - mu))[:, None]).T @ X)
    se = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    z = beta / se
    pvals = 2 * stats.norm.sf(np.abs(z))
    zcrit = float(stats.norm.ppf((1 + p.ci_level) / 2))
    i = 1 + _reported_index(terms, p)
    labels = ["(intercept)"] + [lab for lab, _ in design]
    loglik = float(np.sum(Y * np.log(np.clip(mu, 1e-300, None)) + (1 - Y) * np.log(np.clip(1 - mu, 1e-300, None))))
    meta: dict[str, Any] = {
        "method": "binary logistic regression, maximum likelihood (Newton-Raphson); Wald SEs, z tests and CIs",
        "outcome": label, "event": _display(p.event) if p.event is not None else 1, "predictor": labels[i], "n": n,
        "n_rows_in_population": int(pop.sum()), "n_dropped_incomplete": int(pop.sum()) - n, "n_events": int(Y.sum()),
        "categorical": list(p.categorical), "interactions": [list(x) for x in p.interactions], "ci_level": p.ci_level,
        "coefficients": {lab: {"coefficient": float(beta[j]), "odds_ratio": float(math.exp(beta[j])),
                               "std_error": _clean(float(se[j])), "z_statistic": _clean(float(z[j])),
                               "p_value": _clean(float(pvals[j]))} for j, lab in enumerate(labels)},
        "log_likelihood": loglik, "numpy_version": np.__version__, "scipy_version": scipy.__version__,
    }
    if p.report == "n":
        return OpResult(n, "count", meta)
    out = {"odds_ratio": math.exp(beta[i]), "or_ci_lower": math.exp(beta[i] - zcrit * se[i]),
           "or_ci_upper": math.exp(beta[i] + zcrit * se[i]), "coefficient": beta[i], "std_error": se[i],
           "z_statistic": z[i], "p_value": pvals[i]}[p.report]
    return OpResult(float(out), "raw", meta)


# denominator of each rate metric, named for the error raised when it is zero
_METRIC_DENOMINATORS = {
    "accuracy": "no rows", "precision": "no rows were predicted positive (TP+FP=0)", "recall": "no actual positives (TP+FN=0)",
    "sensitivity": "no actual positives (TP+FN=0)", "specificity": "no actual negatives (TN+FP=0)",
    "npv": "no rows were predicted negative (TN+FN=0)", "f1": "TP+FP+FN=0",
    "balanced_accuracy": "it needs both actual positives and actual negatives",
}


def op_classification_metrics(ctx: OpContext, p: ClassificationMetricsParams) -> OpResult:
    t = ctx.table()
    pop = ctx.population(t)
    truth = t.series(p.true_column).map(norm_text).to_numpy()
    pred = t.series(p.predicted_column).map(norm_text).to_numpy()
    ok = pop & (truth != "") & (pred != "")
    if not ok.any():
        raise TableError("no rows in the population have both a true and a predicted label")
    pos = norm_text(p.positive_label)
    if not np.any(ok & ((truth == pos) | (pred == pos))):
        raise TableError(f"positive_label {p.positive_label!r} occurs in neither {p.true_column!r} nor {p.predicted_column!r}; "
                         f"true labels present include {t.distinct_values(p.true_column, 15)}")
    a, b = truth[ok] == pos, pred[ok] == pos
    tp, fp = int(np.sum(a & b)), int(np.sum(~a & b))
    fn, tn = int(np.sum(a & ~b)), int(np.sum(~a & ~b))
    n = tp + fp + fn + tn

    def ratio(num: int, den: int) -> float | None:
        return num / den if den else None

    sens, spec = ratio(tp, tp + fn), ratio(tn, tn + fp)
    metrics = {"accuracy": ratio(tp + tn, n), "precision": ratio(tp, tp + fp), "recall": sens, "sensitivity": sens,
               "specificity": spec, "npv": ratio(tn, tn + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn),
               "balanced_accuracy": (sens + spec) / 2 if sens is not None and spec is not None else None}
    counts = {"tp": tp, "fp": fp, "tn": tn, "fn": fn}
    shown = lambda col: sorted(set(t.series(col)[ok].map(_display)))[:20]  # noqa: E731
    meta: dict[str, Any] = {"n": n, "n_rows_in_population": int(pop.sum()), "n_dropped_blank_label": int(pop.sum()) - n,
                            "positive_label": _display(p.positive_label), "negative_class": "every other label (one-vs-rest)",
                            "label_matching": "case- and whitespace-insensitive", "confusion_matrix": counts, "metrics": metrics,
                            "f1_definition": "2TP/(2TP+FP+FN)", "true_labels": shown(p.true_column), "predicted_labels": shown(p.predicted_column)}
    if p.report in counts:
        return OpResult(counts[p.report], "count", meta)
    value = metrics[p.report]
    if value is None:
        raise TableError(f"{p.report} is undefined here: {_METRIC_DENOMINATORS[p.report]}")
    return OpResult(float(value), "proportion", meta)


def op_paired_test(ctx: OpContext, p: PairedTestParams) -> OpResult:
    t = ctx.table()
    pop = ctx.population(t)
    a, b = ctx.numeric(t, p.column_a, pop), ctx.numeric(t, p.column_b, pop)
    ok = pop & ~np.isnan(a) & ~np.isnan(b)
    xa, xb = a[ok], b[ok]
    d = xa - xb
    n = len(d)
    if n < 2:
        raise TableError(f"fewer than 2 complete pairs (n={n})")
    meta: dict[str, Any] = {"n_pairs": n, "n_dropped_incomplete": int(pop.sum()) - n,
                            "difference": f"{t.resolve(p.column_a).label()} - {t.resolve(p.column_b).label()}",
                            "mean_difference": float(np.mean(d)), "median_difference": float(np.median(d)),
                            "sd_difference": float(np.std(d, ddof=1))}
    if p.method == "ttest_paired":
        if np.ptp(d) <= 1e-12 * float(np.max(np.abs(d))):
            raise TableError("every paired difference is the same, so the paired t statistic is undefined")
        res = stats.ttest_rel(xa, xb, alternative=p.alternative)
        meta["test"] = _scipy("scipy.stats.ttest_rel", alternative=p.alternative, df=n - 1)
    else:
        nonzero = d[d != 0]
        if len(nonzero) == 0:
            raise TableError("every paired difference is zero, so the Wilcoxon signed-rank test is undefined")
        ranks = stats.rankdata(np.abs(nonzero))
        res = stats.wilcoxon(d, zero_method="wilcox", correction=False, alternative=p.alternative, method="auto")
        meta["test"] = _scipy("scipy.stats.wilcoxon", zero_method="wilcox", correction=False, alternative=p.alternative, method="auto",
                              n_nonzero=int(len(nonzero)), n_zero_dropped=int(n - len(nonzero)),
                              has_ties=bool(len(np.unique(np.abs(nonzero))) < len(nonzero)),
                              rank_sum_positive=float(ranks[nonzero > 0].sum()), rank_sum_negative=float(ranks[nonzero < 0].sum()),
                              statistic_definition="two-sided: min(W+, W-); one-sided: W+ (sum of ranks of positive differences)")
    meta["test"].update({"statistic": float(res.statistic), "pvalue": float(res.pvalue)})
    out = {"p_value": float(res.pvalue), "statistic": float(res.statistic),
           "mean_difference": meta["mean_difference"], "median_difference": meta["median_difference"]}[p.report]
    return OpResult(out, "raw", meta)


def op_k_group_test(ctx: OpContext, p: KGroupTestParams) -> OpResult:
    t = ctx.table()
    pop = ctx.population(t)
    values = ctx.numeric(t, p.value_column, pop)
    keys = t.series(p.group_column).map(norm_text).to_numpy()
    shown = t.series(p.group_column).map(_display).to_numpy()
    usable = pop & ~np.isnan(values) & (keys != "")
    meta: dict[str, Any] = {}
    if p.groups is not None:
        wanted = [norm_text(g) for g in p.groups]
        if len(set(wanted)) != len(wanted):
            raise TableError(f"groups lists a group more than once: {p.groups}")
        present = set(keys[pop])
        missing = [g for g, w in zip(p.groups, wanted) if w not in present]
        if missing:
            raise TableError(f"group(s) {missing} never occur in column {p.group_column!r} within the population; "
                             f"values present include {t.distinct_values(p.group_column, 15)}")
    else:
        wanted = sorted(set(keys[usable]))
        meta["groups_without_values"] = sorted({shown[i] for i in np.flatnonzero(pop & (keys != ""))} - {shown[i] for i in np.flatnonzero(usable)})
    samples, per = [], {}
    for w in wanted:
        m = usable & (keys == w)
        label = shown[np.flatnonzero(pop & (keys == w))[0]]
        if not m.any():
            raise TableError(f"group {label!r} has no numeric values in column {p.value_column!r}")
        x = values[m]
        samples.append(x)
        per[label] = {"n": int(len(x)), "mean": float(np.mean(x)), "median": float(np.median(x))}
    k, n_total = len(samples), int(sum(len(x) for x in samples))
    if k < 2:
        raise TableError(f"need at least 2 groups with values, found {k}")
    if n_total <= k:
        raise TableError(f"too few observations: N={n_total} for k={k} groups (need N > k)")
    meta.update({"k_groups": k, "n_total": n_total, "per_group": per})
    if p.method == "anova":
        ss_within = float(sum(((x - x.mean()) ** 2).sum() for x in samples))
        if ss_within == 0:
            raise TableError("no variation within any group, so the F statistic is undefined")
        res = stats.f_oneway(*samples)
        meta["test"] = _scipy("scipy.stats.f_oneway", equal_var=True, df_between=k - 1, df_within=n_total - k)
    else:
        if np.ptp(np.concatenate(samples)) == 0:
            raise TableError("all values are identical, so the Kruskal-Wallis statistic is undefined")
        res = stats.kruskal(*samples)
        meta["test"] = _scipy("scipy.stats.kruskal", tie_corrected=True, df=k - 1, p_value_definition="chi-square approximation")
    meta["test"].update({"statistic": float(res.statistic), "pvalue": float(res.pvalue)})
    return OpResult(float(res.pvalue if p.report == "p_value" else res.statistic), "raw", meta)


def op_sum_check(ctx: OpContext, p: SumParams) -> OpResult:
    if p.values is not None:
        vals = [ctx.value(v, f"value[{i}]") for i, v in enumerate(p.values)]
        return OpResult(float(sum(vals)), "raw", {"terms": vals})
    t = ctx.table()
    pop = ctx.population(t)
    values = ctx.numeric(t, p.column, pop)
    keep = pop & ~np.isnan(values)
    used = values[keep]
    totals = subtotal_positions(used.tolist())
    if not totals:
        return OpResult(float(used.sum()), "raw", {"n_terms": int(len(used))})
    rows = np.asarray(t.row_numbers)[keep]
    parts = np.delete(used, totals)
    return OpResult(float(parts.sum()), "raw", {"n_terms": int(len(parts)), "subtotal_rows_excluded": [int(rows[i]) for i in totals],
                                                "sum_with_subtotals": float(used.sum())})


def subtotal_positions(values: list[float]) -> list[int]:
    """Positions of subtotal rows, when the column is made of blocks that each end in their own sum.

    Tables often print a subtotal after each group (stages I, II, III, then 'I-III') or a grand total last; summing
    such a column counts every unit twice. The pattern must cover the whole column: at least two blocks of two or
    more parts each closed by its exact sum (optionally followed by a grand total), or one block of three or more
    parts closed by its sum. Otherwise nothing is excluded.
    """
    def same(a: float, b: float) -> bool:
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))

    totals: list[int] = []
    block, n_block, grand = 0.0, 0, 0.0
    for i, v in enumerate(values):
        if n_block >= 2 and same(v, block):
            totals.append(i)
            grand += block
            block, n_block = 0.0, 0
        elif n_block == 0 and len(totals) >= 2 and same(v, grand) and i == len(values) - 1:
            totals.append(i)  # a grand total of the subtotalled blocks
        else:
            block += v
            n_block += 1
    if n_block:
        return []
    if len(totals) >= 2:
        return totals
    return totals if totals and totals[0] >= 3 else []


def op_sign_consistency(ctx: OpContext, p: SignConsistencyParams) -> OpResult:
    t = ctx.table()
    pop = ctx.population(t)
    a = ctx.numeric(t, p.column_a, pop)
    if p.column_b is not None:
        b = ctx.numeric(t, p.column_b, pop)
        ok = pop & ~np.isnan(a) & ~np.isnan(b) & (a != 0) & (b != 0)
        agree = ok & (np.sign(a) == np.sign(b))
    else:
        lab = t.series(p.label_column).map(norm_text).to_numpy()
        pos = np.isin(lab, [norm_text(x) for x in p.positive_labels])
        neg = np.isin(lab, [norm_text(x) for x in p.negative_labels])
        ok = pop & ~np.isnan(a) & (a != 0) & (pos | neg)
        agree = ok & (((a > 0) & pos) | ((a < 0) & neg))
    n = int(ok.sum())
    if n == 0:
        raise TableError("no rows to compare")
    return OpResult(int(agree.sum()) / n, "proportion", {"n_compared": n, "n_agree": int(agree.sum())})


def op_lookup_value(ctx: OpContext, p: LookupParams) -> OpResult:
    value = ctx.value(p.value, "value")
    meta: dict[str, Any] = {}
    if p.value.literal is None and p.value.column is None:  # one cell: record what it is, for readers and the re-check
        meta = {"cell": p.value.anchor, **cell_labels(ctx.store, p.value.anchor)}
    return OpResult(value, "raw", meta)


_BINOPS = {ast.Add: _op.add, ast.Sub: _op.sub, ast.Mult: _op.mul, ast.Div: _op.truediv, ast.Pow: _op.pow}
_UNARY = {ast.USub: _op.neg, ast.UAdd: _op.pos}
_FUNCS: dict[str, Callable[..., float]] = {
    "sqrt": math.sqrt, "log": math.log, "log2": math.log2, "log10": math.log10, "exp": math.exp,
    "abs": abs, "min": min, "max": max,
}


def safe_eval(expression: str, variables: dict[str, float]) -> float:
    """Evaluate arithmetic over named numbers. Only numbers, names, + - * / **, and a few math functions."""
    tree = ast.parse(expression, mode="eval")

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in variables:
                raise ValueError(f"unknown variable {node.id!r}")
            return variables[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            right = ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 64:
                raise ValueError("exponent too large")
            return _BINOPS[type(node.op)](ev(node.left), right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
            return float(_FUNCS[node.func.id](*[ev(a) for a in node.args]))
        raise ValueError(f"disallowed expression element: {ast.dump(node)[:80]}")

    return float(ev(tree))


def formula_names(expression: str) -> set[str]:
    return {n.id for n in ast.walk(ast.parse(expression, mode="eval")) if isinstance(n, ast.Name)} - set(_FUNCS)


def op_formula(ctx: OpContext, p: FormulaParams) -> OpResult:
    values = {name: ctx.value(ref, name) for name, ref in p.variables.items()}
    try:
        out = safe_eval(p.expression, values)
    except ZeroDivisionError as exc:
        raise TableError(f"division by zero in {p.expression!r}") from exc
    return OpResult(out, p.scale, {"expression": p.expression, "inputs": values})


def op_python_code(ctx: OpContext, p: CodeParams) -> OpResult:
    """A checked script (execution/checked_code.py) over the supplied tables named in input_evidence, in order."""
    from reviewer.execution.checked_code import frame_for_code, run_checked
    tables = [ctx.table(a) for a in ctx.spec.input_evidence]
    frames = [frame_for_code(t) for t in tables]
    value = run_checked(p.code, frames, timeout=max(5.0, ctx.spec.execution_budget_seconds - 3))
    return OpResult(value, p.scale, {"code": p.code, "rows": [len(f) for f in frames], "lane_note": "model-written code"})


# ---------------------------------------------------------------- registry


@dataclass(frozen=True)
class OperatorDef:
    name: str
    params: type[BaseModel]
    fn: Callable[[OpContext, Any], OpResult]
    reads_table: Callable[[Any], bool]
    numeric_columns: Callable[[Any], list[str]] = lambda p: []
    summary: str = ""

    @property
    def code_hash(self) -> str:
        source = inspect.getsource(self.fn) + json.dumps(self.params.model_json_schema(), sort_keys=True)
        return hashlib.sha256(source.encode("utf-8")).hexdigest()


_ALWAYS: Callable[[Any], bool] = lambda p: True  # noqa: E731
_NEVER: Callable[[Any], bool] = lambda p: False  # noqa: E731


def _cols(*names: str) -> Callable[[Any], list[str]]:
    return lambda p: [getattr(p, n) for n in names if getattr(p, n, None)]


OPERATORS: dict[str, OperatorDef] = {
    d.name: d
    for d in [
        OperatorDef("cohort_count", CohortCountParams, op_cohort_count, _ALWAYS, summary="rows (or distinct IDs) in the population; per group with group_by"),
        OperatorDef("grouped_rate", GroupedRateParams, op_grouped_rate, _ALWAYS,
                    summary="event rate k/n; aggregation pooled | per_group | median_of_groups | mean_of_groups; optional binomial test / CI"),
        OperatorDef("grouped_aggregate", GroupedAggregateParams, op_grouped_aggregate, _ALWAYS, _cols("column"),
                    summary="mean/median/sum/sd/... or quartiles q1/q3, iqr (q3-q1), percentile (set percentile 0-100) of a numeric column; "
                            "aggregation overall | per_group | median_of_groups | mean_of_groups; quantile_method linear (default: R type 7, "
                            "Excel QUARTILE.INC) or weibull (R type 6: SPSS, Minitab, Excel QUARTILE.EXC)"),
        OperatorDef("log2_fold_change", Log2FoldChangeParams, op_log2_fold_change, _ALWAYS,
                    lambda p: [c for c in (p.numerator, p.denominator, p.value_column) if c],
                    summary="log ratio numerator/denominator per row (vector, or one selected row) or of two group means"),
        OperatorDef("binomial_se", BinomialSEParams, op_binomial_se, _NEVER, summary="sqrt(p(1-p)/n) from p or k, and n"),
        OperatorDef("binomial_test", BinomialTestParams, op_binomial_test, _NEVER, summary="exact binomial test p-value"),
        OperatorDef("contingency_test", ContingencyParams, op_contingency_test, lambda p: p.row_column is not None,
                    lambda p: [c for c in (p.row_column, p.col_column, p.strata_column) if c],
                    summary="chi-square or Fisher exact test on explicit counts or a cross-tabulation of two columns; "
                            "2x2 odds_ratio with Woolf ci_lower/ci_upper (row_level = exposed, col_level = outcome); "
                            "mantel_haenszel: odds ratio adjusted for strata_column, its CI, and the CMH chi-square test"),
        OperatorDef("two_group_test", TwoGroupTestParams, op_two_group_test, _ALWAYS, _cols("value_column"),
                    summary="Mann-Whitney U or t-test between two groups of rows"),
        OperatorDef("correlation", CorrelationParams, op_correlation, _ALWAYS, _cols("x", "y"), summary="Pearson or Spearman correlation"),
        OperatorDef("linear_regression", LinearRegressionParams, op_linear_regression, _ALWAYS,
                    lambda p: [p.outcome, p.predictor, *p.covariates],
                    summary="OLS of outcome on predictor (+ covariates) over complete rows; coefficient/std_error/t_statistic/p_value "
                            "/ci_lower/ci_upper are the predictor's (two-sided t, n-k df; with `level` for a categorical predictor); "
                            "categorical columns get treatment coding, interactions add product terms (ANCOVA, two-way ANOVA); "
                            "f_statistic/f_p_value test one term (test_term; sequential as R anova(), or drop); also intercept, "
                            "r_squared, adj_r_squared, n; se_type hc1 = robust SEs"),
        OperatorDef("logistic_regression", LogisticRegressionParams, op_logistic_regression, _ALWAYS,
                    lambda p: [p.outcome, p.predictor, *p.covariates],
                    summary="binary logistic regression (maximum likelihood) of outcome (0/1, or `event`) on predictor + covariates: "
                            "the predictor's adjusted odds_ratio, or_ci_lower/or_ci_upper (Wald), coefficient, std_error, "
                            "z_statistic, p_value, n; categorical columns, reference levels and interactions as in linear_regression"),
        OperatorDef("classification_metrics", ClassificationMetricsParams, op_classification_metrics, _ALWAYS,
                    summary="confusion matrix of true vs predicted labels (positive_label vs every other label); precision = PPV, "
                            "recall = sensitivity, npv, f1, balanced_accuracy, or the counts tp/fp/tn/fn"),
        OperatorDef("paired_test", PairedTestParams, op_paired_test, _ALWAYS, _cols("column_a", "column_b"),
                    summary="paired t-test or Wilcoxon signed-rank on column_a - column_b of the same rows (zero differences dropped "
                            "for Wilcoxon); also mean_difference, median_difference"),
        OperatorDef("k_group_test", KGroupTestParams, op_k_group_test, _ALWAYS, _cols("value_column"),
                    summary="one-way ANOVA (F) or Kruskal-Wallis (H, tie-corrected) across the groups of group_column, "
                            "or only the listed groups"),
        OperatorDef("sum_check", SumParams, op_sum_check, lambda p: p.column is not None, _cols("column"), summary="sum of a column or of listed values"),
        OperatorDef("sign_consistency", SignConsistencyParams, op_sign_consistency, _ALWAYS, _cols("column_a", "column_b"),
                    summary="share of rows whose signs agree between two columns or with up/down labels"),
        OperatorDef("lookup_value", LookupParams, op_lookup_value, _NEVER, summary="read one value (cell, table lookup, or cited literal)"),
        OperatorDef("erratum_check", LookupParams, op_lookup_value, _NEVER,
                    summary="read the value an erratum is about, so the comparator can tell corrected from original"),
        OperatorDef("formula", FormulaParams, op_formula, _NEVER,
                    summary="arithmetic (+ - * / ** sqrt log log2 log10 exp abs min max) over named cited values"),
        OperatorDef("python_code", CodeParams, op_python_code, _ALWAYS,
                    summary="checked script over the input tables (offered only in the code round)"),
    ]
}
CODE_ONLY = frozenset({"python_code"})  # never listed in the main compiler prompt: only the code round offers it


def _type_name(spec: dict[str, Any]) -> str:
    if "$ref" in spec:
        return spec["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in spec:
        return "|".join(t for t in (_type_name(x) for x in spec["anyOf"]) if t != "null")
    if "enum" in spec:
        return "|".join(map(str, spec["enum"]))
    t = spec.get("type")
    if t == "array":
        return f"[{_type_name(spec.get('items', {}))}]"
    if t == "object":
        ap = spec.get("additionalProperties")
        return f"{{name: {_type_name(ap)}}}" if isinstance(ap, dict) else "object"
    return {"string": "str", "number": "number", "integer": "int", "boolean": "bool", "null": "null"}.get(t, "any")


TYPE_NOTES = (
    "Filter = {column, op, value}; RowSelector = {column, equals}; "
    "ValueRef = {anchor: cell} | {anchor: table, column, row: RowSelector} | {literal: number, anchor: page where printed}; "
    "BinomialTestOpts = {null_proportion, alternative?}; CIOpts = {level?, method?: exact|wilson|wilsoncc}"
)


def operator_catalogue() -> str:
    """Compact description of every operator and its parameters, for the compiler prompt."""
    lines = []
    for d in OPERATORS.values():
        if d.name in CODE_ONLY:
            continue
        schema = d.params.model_json_schema()
        req = set(schema.get("required", []))
        args = [f"{name}{'' if name in req else '?'}: {_type_name(spec)}" for name, spec in schema.get("properties", {}).items()]
        lines.append(f"- {d.name}({', '.join(args)}): {d.summary}")
    lines.append(TYPE_NOTES)
    return "\n".join(lines)
