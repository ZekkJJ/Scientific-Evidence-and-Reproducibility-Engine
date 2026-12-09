"""Deterministic SIR validator: nothing an LLM proposes runs until it passes these checks.

A test is rejected when it names an unknown operator, cites anchors that do not exist, omits a
methodology citation, uses columns or filter values the table does not have, reads qualified
numeric data without a qualifier policy, keys rows by a column from another side-by-side block,
cites a number that is not printed where it says, or carries the value it is meant to recompute.
Reported values are checked too: a number that is not printed at its anchor is dropped, so the
comparator never grades against a fabricated target.

A few deterministic repairs run first, each for a mechanical slip that would otherwise throw away a correct
test or a printed value: a value cited at a whole table is re-cited at the line or cell that prints it, a printed
number bound to the test that reads it as an input is unbound, a value written into a test's prose is masked, and
a formula that types an anchored input's number instead of its name is bound to that name. None of them lets a
test see the value it recomputes; anything ambiguous is left for the validator to reject.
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
from reviewer.execution.operators import (AGGREGATIONS, OPERATORS, CodeParams, Filter, FormulaParams, RowSelector, ValueRef, formula_names,
                                          safe_eval)
from reviewer.execution.receipts import ReportedValue
from reviewer.execution.tables import (Column, Table, TableError, cell_anchor_of, cells_printing, load_table, norm_text,
                                       row_mask)
from reviewer.ingestion.discovery import COLLECTION_ID
from reviewer.textnorm import blind_targets, contains, half_unit, mask_numbers, normalize, number_printed_in, printed_numbers

COLUMN_FIELDS = ("column", "distinct", "numerator", "denominator", "key_column", "value_column", "group_column",
                 "row_column", "col_column", "x", "y", "column_a", "column_b", "label_column",
                 "outcome", "predictor", "covariates", "true_column", "predicted_column", "strata_column", "categorical")
ID_FIELDS = ("key_column",)
HARMLESS_CONSTANTS = {0.0, 1.0, 2.0, 10.0, 100.0}
TABLE_SOURCES = ("csv", "excel_sheet", "rdata_object")
MAX_SCAN_CELLS = 3_000_000
NUMBER_WORDS = {w: float(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
GROUPED_AGGS = ("per_group", "median_of_groups", "mean_of_groups")
PLAIN_COUNTS = ("exact", "not_available", "text", "blank")  # cell kinds that need no qualifier policy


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
        self._qualified: dict[tuple[str, str], bool] = {}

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

    def _holds_qualified(self, table: Table, ref: str) -> bool:
        """Whether a numeric column holds qualified cells (censored values such as '<0.5' or '*715'). Only then does
        the executor need a qualifier_policy: without such cells every policy, and none, computes the same result."""
        key = (table.anchor_id, ref)
        if key not in self._qualified:
            try:
                _, counts = table.numeric(ref, "exclude_qualified")
                self._qualified[key] = any(n for q, n in counts.items() if q not in PLAIN_COUNTS)
            except TableError:
                self._qualified[key] = False  # an unknown column is reported by the column check
        return self._qualified[key]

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
            n = int(row_mask(table.series(ref.row.column), ref.row.equals).sum())
            if n != 1:
                errors.append(f"{where}: row selector {ref.row.column}={ref.row.equals!r} matches {n} rows, need exactly 1")
            if col.group and key.group and col.group != key.group:
                errors.append(f"{where}: row key column {key.label()!r} is in a different column block than {col.label()!r}")
            return
        anchor = self.store.resolve(ref.anchor)
        if anchor.source_type != "excel_cell" or len(anchor.location.get("values", [[]])) != 1 or len(anchor.location["values"][0]) != 1:
            errors.append(f"{where}: {ref.anchor!r} is not a single spreadsheet cell; use a table lookup or a literal")

    def _code(self, spec: SIRTestSpec, params: CodeParams) -> list[str]:
        return _code_errors(self, spec, params)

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
        # two names bound to the same table cell (a group count used as its own total: 605/605) is a misread input
        seen: dict[tuple, str] = {}
        for name, ref in params.variables.items():
            if ref.literal is not None:
                continue
            key = (ref.anchor, ref.column, ref.row.column if ref.row else None, str(ref.row.equals) if ref.row else None)
            if key in seen:
                errors.append(f"parameters.variables {seen[key]!r} and {name!r} read the same value ({ref.anchor}"
                              f"{f', {ref.column}' if ref.column else ''}); each input must be its own quantity")
            else:
                seen[key] = name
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
            event = getattr(params, "event", None)
            if isinstance(event, list):  # grouped_rate: filters that define the event
                for i, f in enumerate(event):
                    if self._column(table, f.column, errors, f"parameters.event[{i}]"):
                        self._filter_value(table, f, errors, f"parameters.event[{i}]")
            # levels a model or a 2x2 table names must occur in their column (a reference level 'mixed-anonymity' where
            # the data say 'mixed-anonymous' stops the test at run time)
            levels = []
            if event is not None and not isinstance(event, list) and cols.get("outcome") is not None:
                levels.append(("event", params.outcome, event))
            for col, level in (getattr(params, "reference", None) or {}).items():
                levels.append((f"reference[{col!r}]", col, level))
            if getattr(params, "level", None) is not None and cols.get("predictor") is not None:
                levels.append(("level", params.predictor, params.level))
            for name, col_field in (("row_level", "row_column"), ("col_level", "col_column")):
                if getattr(params, name, None) is not None and cols.get(col_field) is not None:
                    levels.append((name, getattr(params, col_field), getattr(params, name)))
            for name, col, level in levels:
                if self._column(table, col, errors, f"parameters.{name}"):
                    self._filter_value(table, Filter(column=col, op="==", value=level), errors, f"parameters.{name}")
            # group labels must occur in their column ('mixed' where the data say 'mixed-anonymous' runs on an empty group)
            gcol = getattr(params, "group_column", None)
            if isinstance(gcol, str) and cols.get("group_column") is not None:
                for name in ("group_a", "group_b"):
                    label = getattr(params, name, None)
                    if label is not None and not isinstance(label, (list, dict)):
                        self._filter_value(table, Filter(column=gcol, op="==", value=label), errors, f"parameters.{name}")
            lcol = getattr(params, "label_column", None)
            if isinstance(lcol, str) and cols.get("label_column") is not None:
                for name in ("positive_labels", "negative_labels"):
                    labels = getattr(params, name, None) or []
                    if labels:
                        self._filter_value(table, Filter(column=lcol, op="in", value=list(labels)), errors, f"parameters.{name}")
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
            numeric = [c for c in op.numeric_columns(params) if self._holds_qualified(table, c)]
            if numeric and spec.qualifier_policy is None:
                errors.append(f"qualifier_policy is required for numeric columns {numeric} "
                              f"(exclude_qualified | use_reported_limit | fail_on_qualified)")
        for model in _walk_models(params):
            if isinstance(model, ValueRef):
                self._value_ref(model, errors, "parameters")
        if isinstance(params, FormulaParams):
            errors += self._formula(params)
        if isinstance(params, CodeParams):
            errors += self._code(spec, params)

        targets = [rv for rv in reported if rv.test_id == spec.test_id]
        for path, number in _numbers(spec.parameters, "parameters"):
            if number in HARMLESS_CONSTANTS:
                continue
            if one_input_among_many(params, path):
                continue  # a mean of ten values, one of which happens to print the same digits as the mean
            for rv in targets:
                if _same_number(number, rv):
                    errors.append(f"target leakage: {path} = {number:g} is the reported value {rv.text!r} this test must recompute")
        if isinstance(params, CodeParams):
            for number, _ in printed_numbers(params.code):
                if number in HARMLESS_CONSTANTS:
                    continue
                for rv in targets:
                    if _same_number(number, rv) or (rv.value is not None and math.isclose(number, rv.value, rel_tol=1e-9)):
                        errors.append(f"target leakage: the code contains {rv.text!r}, the value this test must recompute")
        for field_name, text in [("description", spec.description)] + [(f"assumptions[{i}]", a) for i, a in enumerate(spec.assumptions)]:
            for number, _ in printed_numbers(text):
                if number in HARMLESS_CONSTANTS:
                    continue
                for rv in targets:
                    if _same_number(number, rv) or (rv.value is not None and math.isclose(number, rv.value, rel_tol=1e-9)):
                        errors.append(f"target leakage: {field_name} mentions {rv.text!r}, the value this test must recompute")
        return errors


def _code_errors(validator: "SpecValidator", spec: SIRTestSpec, params: CodeParams) -> list[str]:
    """A checked script reads only supplied tables (every input_evidence anchor) and passes the static allowlist."""
    from reviewer.execution.checked_code import check_code
    errors = []
    for i, anchor in enumerate(spec.input_evidence):
        try:
            validator.table(anchor)
        except TableError as exc:
            errors.append(f"input_evidence[{i}] must be a supplied table for python_code: {str(exc)[:160]}")
    if spec.population.get("filters") or spec.group_by:
        errors.append("python_code takes no population filters or group_by: select rows inside the code")
    return errors + [f"parameters.code: {e}" for e in check_code(params.code)]


def one_input_among_many(params: Any, path: str) -> bool:
    """Whether `path` is the literal of one formula variable that moves the result by less than half its own change,
    as one value among three or more in a sum or mean does. Such an input can equal the printed result by coincidence
    (a per-row value that equals the mean) without carrying it: the test still computes the result from all inputs.
    A difference or ratio built on the printed value itself moves one for one with it and stays a leak. The minimum or
    maximum of three or more printed values (a range printed in the abstract checked against a table) is allowed."""
    if not isinstance(params, FormulaParams):
        return False
    m = re.fullmatch(r"parameters\.variables\.([^.]+)\.literal", path)
    names = list(params.variables)
    if m is None or m.group(1) not in params.variables or len(names) < 3:
        return False
    try:
        body = ast.parse(params.expression, mode="eval").body
    except SyntaxError:
        return False
    if isinstance(body, ast.Call) and isinstance(body.func, ast.Name) and body.func.id in ("min", "max") and len(body.args) >= 3:
        return True  # the smallest or largest of printed values, checked against a printed range: equal to one by design
    base = {n: 1.0 + 0.37 * i for i, n in enumerate(names)}
    try:
        f0 = safe_eval(params.expression, base)
        f1 = safe_eval(params.expression, {**base, m.group(1): base[m.group(1)] + 1.0})
    except Exception:
        return False
    return math.isfinite(f0) and math.isfinite(f1) and abs(f1 - f0) < 0.5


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


def printed_percent(rv: ReportedValue) -> ReportedValue:
    """A printed percentage the model wrote as a proportion ('75%' with value 0.75): the printed number is restored
    (75, unit percent), so the value is compared as printed instead of being dropped as 'not in its text'. Only when
    the text carries a percent sign, the value itself is not printed and 100 times it is."""
    if rv.value is None or "%" not in (rv.text or "") or half_unit(rv.text, rv.value) is not None:
        return rv
    scaled = round(float(rv.value) * 100, 9)
    if half_unit(rv.text, scaled) is None:
        return rv
    return rv.model_copy(update={"value": scaled, "unit": "percent"})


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
    if half_unit(rv.text, rv.value) is None and NUMBER_WORDS.get(rv.text.strip().casefold()) != rv.value:
        errors.append(f"value {rv.value} does not appear in its printed text {rv.text!r}")
    text = anchor.content_excerpt
    if anchor.source_type == "excel_cell":
        if not number_printed_in(rv.value, text):
            errors.append(f"{rv.text!r} is not the value at {rv.anchor}")
    elif not (contains(text, rv.text, fuzzy=rv.anchor in ocr_pages) or number_printed_in(rv.value, text)
              or (_whole_table(anchor) and locate_in_table(rv, store)[0])):
        errors.append(f"{rv.text!r} is not printed at {rv.anchor}")
    return errors


# ---------------------------------------------------------------- deterministic repairs (see the module docstring)


def _whole_table(anchor) -> bool:
    """A sheet, a whole CSV file or a whole R data frame: its excerpt is a summary, not the cells."""
    if anchor is None or anchor.source_type not in TABLE_SOURCES:
        return False
    if anchor.source_type == "csv":
        return anchor.anchor_id == f"{anchor.paper_id}:{anchor.source_path}"
    if anchor.source_type == "rdata_object":
        return "slice" not in anchor.location
    return True


_LABEL_WORD = re.compile(r"[a-z0-9]+")
_LABEL_STOP = {"the", "and", "for", "with", "from", "into", "per", "all", "any", "total", "value", "values", "number", "count",
               "pct", "percent", "percentage", "rate", "ratio", "mean", "median", "group", "groups", "col", "row", "n"}


def _label_words(text: Any) -> set[str]:
    """Distinctive words of a label: lower-case, split on any non-alphanumeric (so 'point_mutation_pct' gives
    'point' and 'mutation'), a plural 's' dropped, generic words removed."""
    words = set()
    for w in _LABEL_WORD.findall(norm_text(text).replace("_", " ")):
        if len(w) < 2 or w in _LABEL_STOP or w.isdigit():
            continue
        words.add(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return words


def _label_matches(label: Any, wanted: str) -> bool:
    lab, want = norm_text(label), norm_text(wanted)
    if not lab or not want:
        return False
    if lab == want:
        return True
    if re.search(rf"(?<![a-z0-9]){re.escape(lab)}(?![a-z0-9])", want) or re.search(rf"(?<![a-z0-9]){re.escape(want)}(?![a-z0-9])", lab):
        return len(min(lab, want, key=len)) >= 2
    return bool(_label_words(lab) & _label_words(want))


def _row_label(table: Table, row: int, col: Column) -> str | None:
    """The row's label: the first text cell to the left of `col` (as `cell_labels` reads it)."""
    for c in table.columns:
        if c.index >= col.index:
            break
        v = table.df.iloc[row][c.key]
        if v is None or (isinstance(v, float) and v != v) or not str(v).strip():
            continue
        if not _is_number(v):
            return str(v).strip()
    return None


def _is_number(v: Any) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, (int, float)):
        return v == v
    try:
        float(str(v).strip().replace(",", ""))
        return True
    except ValueError:
        return False


def locate_in_table(rv: ReportedValue, store: EvidenceStore) -> tuple[bool, str | None]:
    """Find a printed value among the cells of the table its anchor names. Returns (found, exact anchor): the CSV
    line or the sheet cell that prints it, or None when the table has no finer anchors (R data frames) or when the
    cell cannot be told. When the number occurs in several cells, cells whose row label or column header names the
    value's group (or column) win, then numeric cells win over a number inside text ('11/22'). If more than one
    cell is left, the value stays cited at the table: a guessed row would be a wrong citation."""
    if rv.value is None:
        return False, None
    try:
        table = load_table(store, rv.anchor)
    except (TableError, KeyError, FileNotFoundError, ValueError, IndexError):
        return False, None
    if table.df.size > MAX_SCAN_CELLS or table.kind == "range":
        return False, None
    hits = cells_printing(table, rv.value, rv.unit, rv.text)
    if not hits:
        return False, None
    if len(hits) > 1:
        wanted = [w for w in (rv.group, rv.column.column if rv.column is not None else None) if w]
        if wanted:
            def score(h: tuple[int, Column]) -> int:
                row, col = h
                label = _row_label(table, row, col)
                in_row = any(_label_matches(label, w) for w in wanted) if label else False
                in_head = any(_label_matches(col.header, w) or (col.group and _label_matches(col.group, w)) for w in wanted)
                return 2 * in_row + in_head
            best = max(score(h) for h in hits)
            if best:
                hits = [h for h in hits if score(h) == best]
        numeric = [h for h in hits if _is_number(table.df.iloc[h[0]][h[1].key])]
        if numeric:
            hits = numeric
    exact = {cell_anchor_of(table, *h) for h in hits}
    return True, (exact.pop() if len(exact) == 1 else None)


def reanchor_reported(rv: ReportedValue, store: EvidenceStore) -> ReportedValue:
    """A value cited at a whole table is re-cited at the line or cell that prints it, so the citation is exact and
    its number can be checked there (a table's own excerpt is only a summary such as 'CSV, 4 records')."""
    if rv.value is None or rv.column is not None or not _whole_table(store.resolve(rv.anchor)):
        return rv
    _, exact = locate_in_table(rv, store)
    return rv.model_copy(update={"anchor": exact}) if exact else rv


def unlink_inputs(spec: SIRTestSpec, reported: list[ReportedValue]) -> list[str]:
    """A printed number a test reads as an input is not a number it recomputes. The compiler sometimes binds the
    inputs of an arithmetic check to the test too ('12% (18 of 149)': the test computes 18/149 and all three numbers
    get its test_id), and the leakage rule would then reject a correct test. When the test keeps at least one bound
    value that is not among its inputs, the input bindings are removed instead (in place; the values stay reported).
    A formula must combine at least two inputs, so a test that only copies a printed number is still rejected."""
    inputs = [n for path, n in _numbers(spec.parameters, "parameters") if path.endswith(".literal")]
    if not inputs:
        return []
    bound = [i for i, rv in enumerate(reported) if rv.test_id == spec.test_id and rv.value is not None]
    as_input = [i for i in bound if any(_same_number(x, reported[i]) for x in inputs)]
    if not as_input or len(as_input) == len(bound):
        return []
    if spec.operation == "formula":
        try:
            if len(formula_names(str(spec.parameters.get("expression", "")))) < 2:
                return []
        except SyntaxError:
            return []
    notes = []
    for i in as_input:
        notes.append(f"test {spec.test_id}: printed value {reported[i].text!r} is one of its inputs, not a value it "
                     f"recomputes, so it was unbound from the test")
        reported[i] = reported[i].model_copy(update={"test_id": None})
    return notes


def mask_prose_leaks(raw: dict[str, Any], bound: list[ReportedValue]) -> dict[str, Any]:
    """A test's description and assumptions are prose for the reader; the computation never reads them. A bound
    value written into them is masked there instead of rejecting the whole test."""
    targets = [t for rv in bound if rv.value is not None for t in blind_targets(rv.text, rv.value, rv.unit)]
    if not targets or not isinstance(raw, dict):
        return raw
    out = raw
    desc = raw.get("description")
    if isinstance(desc, str) and desc:
        masked = mask_numbers(desc, targets)
        if masked != normalize(desc):
            out = dict(out, description=masked)
    assumptions = raw.get("assumptions")
    if isinstance(assumptions, list):
        new = [mask_numbers(a, targets) if isinstance(a, str) else a for a in assumptions]
        if any(isinstance(a, str) and n != normalize(a) for a, n in zip(assumptions, new)):
            out = dict(out, assumptions=new)
    return out
