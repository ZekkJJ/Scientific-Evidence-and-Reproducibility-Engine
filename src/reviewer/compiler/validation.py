"""Deterministic SIR validator: nothing an LLM proposes runs until it passes these checks.

A test is rejected when it names an unknown operator, cites anchors that do not exist, omits a
methodology citation, uses columns or filter values the table does not have, reads qualified
numeric data without a qualifier policy, keys rows by a column from another side-by-side block,
cites a number that is not printed where it says, or carries the value it is meant to recompute.
Reported values are checked too: a number that is not printed at its anchor is dropped, so the
comparator never grades against a fabricated target.
"""

from __future__ import annotations

import ast
import copy
import math
import re
from typing import Any, Iterator

from pydantic import BaseModel, ValidationError

from reviewer.compiler.ir import SIRTestSpec
from reviewer.evidence.store import EvidenceStore
from reviewer.execution.operators import AGGREGATIONS, OPERATORS, Filter, FormulaParams, RowSelector, ValueRef, formula_names
from reviewer.execution.receipts import ReportedValue
from reviewer.execution.tables import Table, TableError, load_table, norm_text
from reviewer.ingestion.discovery import COLLECTION_ID
from reviewer.textnorm import contains, half_unit, number_printed_in, printed_numbers

COLUMN_FIELDS = ("column", "distinct", "numerator", "denominator", "key_column", "value_column", "group_column",
                 "row_column", "col_column", "x", "y", "column_a", "column_b", "label_column",
                 "outcome", "predictor", "covariates", "true_column", "predicted_column")
ID_FIELDS = ("key_column",)
HARMLESS_CONSTANTS = {0.0, 1.0, 2.0, 10.0, 100.0}
GROUPED_AGGS = ("per_group", "median_of_groups", "mean_of_groups")


def _owner(anchor: str) -> str:
    return anchor.partition(":")[0]


def _errors(exc: ValidationError) -> list[str]:
    out = []
    for e in exc.errors()[:6]:
        loc = ".".join(str(x) for x in e.get("loc", ()))
        out.append(f"parameters.{loc}: {e.get('msg')}" if loc else str(e.get("msg")))
    return out


def _walk_models(obj: Any) -> Iterator[BaseModel]:
    if isinstance(obj, BaseModel):
        yield obj
        for name in type(obj).model_fields:
            yield from _walk_models(getattr(obj, name))
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _walk_models(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _walk_models(v)


def _numbers(obj: Any, path: str = "") -> Iterator[tuple[str, float]]:
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        yield path, float(obj)
    elif isinstance(obj, str) and path.endswith("expression"):
        try:
            for node in ast.walk(ast.parse(obj, mode="eval")):
                if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                    yield path + "[constant]", float(node.value)
        except SyntaxError:
            return
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _numbers(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _numbers(v, f"{path}[{i}]")


def _same_number(a: float, rv: ReportedValue) -> bool:
    if rv.value is None:
        return False
    targets = [rv.value] + ([rv.value / 100.0] if rv.unit == "percent" else [])
    return any(math.isclose(a, t, rel_tol=1e-9, abs_tol=1e-12) for t in targets)


class SpecValidator:
    def __init__(self, store: EvidenceStore, paper_id: str):
        self.store = store
        self.paper_id = paper_id
        self._tables: dict[str, Table | TableError] = {}

    # ------------------------------------------------------------ helpers

    def table(self, anchor: str) -> Table:
        if anchor not in self._tables:
            try:
                self._tables[anchor] = load_table(self.store, anchor)
            except (TableError, KeyError, FileNotFoundError) as exc:
                self._tables[anchor] = TableError(str(exc))
        hit = self._tables[anchor]
        if isinstance(hit, TableError):
            raise hit
        return hit

    def _anchor_ok(self, anchor: str, errors: list[str], what: str) -> bool:
        if _owner(anchor) not in (self.paper_id, COLLECTION_ID):
            errors.append(f"{what} {anchor!r} belongs to another paper")
            return False
        if not self.store.exists(anchor):
            errors.append(f"{what} {anchor!r} does not exist")
            return False
        return True

    def _column(self, table: Table, ref: str, errors: list[str], where: str):
        try:
            return table.resolve(ref)
        except TableError as exc:
            errors.append(f"{where}: {exc}")
            return None

    def _filter_value(self, table: Table, f: Filter, errors: list[str], where: str) -> None:
        if f.op not in ("==", "!=", "in", "not_in"):
            return
        wanted = f.value if isinstance(f.value, list) else [f.value]
        try:
            present = set(table.series(f.column).map(norm_text))
        except TableError:
            return
        missing = [w for w in wanted if norm_text(w) not in present]
        if missing:
            errors.append(f"{where}: value(s) {missing} never occur in column {f.column!r}; "
                          f"values present include {table.distinct_values(f.column, 15)}")

    def _value_ref(self, ref: ValueRef, errors: list[str], where: str) -> None:
        if not self._anchor_ok(ref.anchor, errors, f"{where} anchor"):
            return
        if ref.literal is not None:
            anchor = self.store.resolve(ref.anchor)
            if anchor.source_type == "excel_cell":
                errors.append(f"{where}: cite spreadsheet cells as {{'anchor': cell}}, not as a literal")
            elif not number_printed_in(ref.literal, anchor.content_excerpt):
                errors.append(f"{where}: the number {ref.literal:g} is not printed at {ref.anchor}")
            return
        if ref.column is not None:
            try:
                table = self.table(ref.anchor)
            except TableError as exc:
                errors.append(f"{where}: {exc}")
                return
            col = self._column(table, ref.column, errors, where)
            key = self._column(table, ref.row.column, errors, where)
            if col is None or key is None:
                return
            n = int((table.series(ref.row.column).map(norm_text) == norm_text(ref.row.equals)).sum())
            if n != 1:
                errors.append(f"{where}: row selector {ref.row.column}={ref.row.equals!r} matches {n} rows, need exactly 1")
            if col.group and key.group and col.group != key.group:
                errors.append(f"{where}: row key column {key.label()!r} is in a different column block than {col.label()!r}")
            return
        anchor = self.store.resolve(ref.anchor)
        if anchor.source_type != "excel_cell" or len(anchor.location.get("values", [[]])) != 1 or len(anchor.location["values"][0]) != 1:
            errors.append(f"{where}: {ref.anchor!r} is not a single spreadsheet cell; use a table lookup or a literal")

    @staticmethod
    def _formula(params: FormulaParams) -> list[str]:
        """Every declared input must be used and every name defined: an ignored input is a misread method."""
        try:
            used = formula_names(params.expression)
        except SyntaxError as exc:
            return [f"parameters.expression does not parse: {exc.msg}"]
        errors = []
        unused = sorted(set(params.variables) - used)
        if unused:
            errors.append(f"parameters.variables {unused} are declared but never used in the expression "
                          f"{params.expression!r}; use them or remove them")
        undefined = sorted(used - set(params.variables))
        if undefined:
            errors.append(f"parameters.expression uses undefined names {undefined}")
        return errors

    # ------------------------------------------------------------ main check

    def validate(self, spec: SIRTestSpec, reported: list[ReportedValue] = ()) -> list[str]:
        errors: list[str] = []
        op = OPERATORS.get(spec.operation)
        if op is None and spec.operation != "codegen":
            return [f"unknown operation {spec.operation!r}; use one of {sorted(OPERATORS)} or 'codegen'"]
        if not spec.method_evidence:
            errors.append("method_evidence is empty: cite where the paper defines this method")
        for a in spec.input_evidence:
            self._anchor_ok(a, errors, "input_evidence")
        for a in spec.method_evidence:
            self._anchor_ok(a, errors, "method_evidence")
        if op is None:
            return errors  # codegen: routed to the sandbox lane, which reports isolation_unavailable here
        try:
            params = op.params.model_validate(spec.parameters)
        except ValidationError as exc:
            return errors + _errors(exc)
        try:
            filters = [Filter.model_validate(f) for f in spec.population.get("filters", [])]
        except ValidationError as exc:
            return errors + [f"population.filters: {m}" for m in _errors(exc)]
        extra = set(spec.population) - {"filters", "description"}
        if extra:
            errors.append(f"population accepts only 'filters' (and 'description'), got {sorted(extra)}")
        if spec.aggregation and spec.aggregation not in AGGREGATIONS:
            errors.append(f"aggregation {spec.aggregation!r} is not one of {AGGREGATIONS}")
        if spec.aggregation in GROUPED_AGGS and not spec.group_by:
            errors.append(f"aggregation {spec.aggregation!r} needs group_by")

        if op.reads_table(params):
            try:
                table = self.table(spec.input_evidence[0])
            except TableError as exc:
                return errors + [f"input_evidence[0] must be a table (sheet, CSV file or R data frame): {exc}"]
            cols = {}
            for name in COLUMN_FIELDS:
                ref = getattr(params, name, None)
                if isinstance(ref, str):
                    cols[name] = self._column(table, ref, errors, f"parameters.{name}")
                elif isinstance(ref, (list, tuple)):  # e.g. regression covariates: every name must be a column
                    for i, r in enumerate(ref):
                        if isinstance(r, str):
                            self._column(table, r, errors, f"parameters.{name}[{i}]")
            for g in spec.group_by:
                self._column(table, g, errors, "group_by")
            for i, f in enumerate(filters):
                if self._column(table, f.column, errors, f"population.filters[{i}]"):
                    self._filter_value(table, f, errors, f"population.filters[{i}]")
            for i, f in enumerate(getattr(params, "event", None) or []):
                if self._column(table, f.column, errors, f"parameters.event[{i}]"):
                    self._filter_value(table, f, errors, f"parameters.event[{i}]")
            sel = getattr(params, "select", None)
            if isinstance(sel, RowSelector) and self._column(table, sel.column, errors, "parameters.select"):
                self._filter_value(table, Filter(column=sel.column, op="==", value=sel.equals), errors, "parameters.select")
                cols["select"] = table.resolve(sel.column)
            value_groups = {c.group for k, c in cols.items() if c is not None and k not in ID_FIELDS + ("select",)}
            if len(value_groups) == 1 and None not in value_groups:
                block = next(iter(value_groups))
                for k in ID_FIELDS + ("select",):
                    c = cols.get(k)
                    if c is not None and c.group and c.group != block:
                        errors.append(f"{k} column {c.label()!r} labels a different side-by-side block than the value "
                                      f"columns ({block!r}); use the key column of that block")
            numeric = op.numeric_columns(params)
            if numeric and spec.qualifier_policy is None:
                errors.append(f"qualifier_policy is required for numeric columns {numeric} "
                              f"(exclude_qualified | use_reported_limit | fail_on_qualified)")
        for model in _walk_models(params):
            if isinstance(model, ValueRef):
                self._value_ref(model, errors, "parameters")
        if isinstance(params, FormulaParams):
            errors += self._formula(params)

        targets = [rv for rv in reported if rv.test_id == spec.test_id]
        for path, number in _numbers(spec.parameters, "parameters"):
            if number in HARMLESS_CONSTANTS:
                continue
            for rv in targets:
                if _same_number(number, rv):
                    errors.append(f"target leakage: {path} = {number:g} is the reported value {rv.text!r} this test must recompute")
        for field_name, text in [("description", spec.description)] + [(f"assumptions[{i}]", a) for i, a in enumerate(spec.assumptions)]:
            for number, _ in printed_numbers(text):
                if number in HARMLESS_CONSTANTS:
                    continue
                for rv in targets:
                    if _same_number(number, rv) or (rv.value is not None and math.isclose(number, rv.value, rel_tol=1e-9)):
                        errors.append(f"target leakage: {field_name} mentions {rv.text!r}, the value this test must recompute")
        return errors


_NUMBER_TOKEN = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w.])")


def bind_formula_literals(raw: dict[str, Any]) -> dict[str, Any]:
    """Repair one mechanical slip before validation: a formula that declares an anchored literal input (a = 18, printed
    on page 4) but writes the number itself into the expression ('18/149*100'). When a number in the expression equals
    exactly one unused input's literal and appears exactly once, it is replaced by that input's name, so the
    computation is unchanged and now cites its evidence. Anything ambiguous is left for the validator to reject: an
    input that is really ignored is a misread method."""
    if not isinstance(raw, dict) or raw.get("operation") != "formula" or not isinstance(raw.get("parameters"), dict):
        return raw
    expr, variables = raw["parameters"].get("expression"), raw["parameters"].get("variables")
    if not isinstance(expr, str) or not isinstance(variables, dict):
        return raw
    try:
        used = formula_names(expr)
    except SyntaxError:
        return raw
    literals = {n: float(v["literal"]) for n, v in variables.items()
                if n not in used and isinstance(v, dict) and isinstance(v.get("literal"), (int, float))
                and not isinstance(v.get("literal"), bool)}
    new = expr
    for name, value in literals.items():
        if sum(1 for v in literals.values() if v == value) != 1:
            continue  # two inputs with the same number: which is which cannot be told
        hits = [m for m in _NUMBER_TOKEN.finditer(new) if float(m.group(1)) == value]
        if len(hits) == 1:
            new = new[:hits[0].start()] + name + new[hits[0].end():]
    if new == expr:
        return raw
    out = copy.deepcopy(raw)
    out["parameters"]["expression"] = new
    return out


def validate_reported(rv: ReportedValue, store: EvidenceStore, paper_id: str, ocr_pages: set[str] = frozenset()) -> list[str]:
    errors: list[str] = []
    if _owner(rv.anchor) not in (paper_id, COLLECTION_ID):
        return [f"reported value anchor {rv.anchor!r} belongs to another paper"]
    anchor = store.resolve(rv.anchor)
    if anchor is None:
        return [f"reported value anchor {rv.anchor!r} does not exist"]
    if rv.column is not None:
        try:
            load_table(store, rv.column.table).resolve(rv.column.column)
        except TableError as exc:
            errors.append(f"reported column: {exc}")
        return errors
    if half_unit(rv.text, rv.value) is None:
        errors.append(f"value {rv.value} does not appear in its printed text {rv.text!r}")
    text = anchor.content_excerpt
    if anchor.source_type == "excel_cell":
        if not number_printed_in(rv.value, text):
            errors.append(f"{rv.text!r} is not the value at {rv.anchor}")
    elif not (contains(text, rv.text, fuzzy=rv.anchor in ocr_pages) or number_printed_in(rv.value, text)):
        errors.append(f"{rv.text!r} is not printed at {rv.anchor}")
    return errors
