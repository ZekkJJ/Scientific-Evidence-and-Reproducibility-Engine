"""Pass 4: the trusted comparator. The only code that sees both the recomputed and the reported value.

It judges agreement, never the claim: 'exact_match' means the recomputed value rounds to the
number as printed; 'tolerance_match' means close but not rounding-consistent; 'direction_reversed'
means the sign (or ratio) is flipped; 'compatible_under_assumption' means only an alternative
interpretation (another estimator, denominator or qualifier policy) reproduces the number.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from reviewer.evidence.store import EvidenceStore
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, ReportedValue
from reviewer.execution.tables import TableError, cell_anchor_of, cell_labels, cells_printing, load_table
from reviewer.textnorm import half_unit

DEFAULT_REL_TOL = 0.01      # tolerance_match: within 1% relative, or 2x the printed precision
APPROX_REL_TOL = 0.10       # a value printed as approximate ('nearly 50%', '~3', 'about 1,000'): within 10% relative
_HEDGE = re.compile(r"(?i)(?:^|[\s(])(?:nearly|almost|approximately|approx\.?|about|around|roughly|circa|ca\.|"
                    r"close to|some|~|≈|∼)\s*[<>]?\s*[-+−]?\$?\d")
VECTOR_MATCH_SHARE = 0.995  # a column relationship holds if >= 99.5% of rows agree
_EPS = 1e-12


def _scale_factor(computed_scale: str, reported_unit: str) -> float:
    """Multiply a reported value by this to put it on the computed scale."""
    if computed_scale == "proportion" and reported_unit == "percent":
        return 0.01
    if computed_scale == "percent" and reported_unit == "proportion":
        return 100.0
    return 1.0


def _float_half(r: float) -> float:
    s = repr(float(r))
    mant = s.split("e")[0]
    dec = len(mant.split(".", 1)[1]) if "." in mant else 0
    if "e" in s:
        return max(1e-300, 0.5 * 10.0 ** (int(s.split("e")[1]) - dec)) if dec <= 6 else abs(r) * 1e-6
    return 0.5 * 10.0 ** (-dec) if dec <= 6 else max(1e-9, abs(r) * 1e-6)


def _result(receipt: ExecutionReceipt, reported: ReportedValue, status: str, recomputed: Any = None,
            delta: float | None = None, notes: str = "") -> ComparisonResult:
    shown = reported.value if reported.value is not None else f"column {reported.column.column} of {reported.column.table}"
    return ComparisonResult(test_id=receipt.test_id, claim_id=reported.claim_id, receipt_run_id=receipt.run_id,
                            reported_value=shown, reported_anchor=reported.anchor, recomputed_value=recomputed,
                            match_status=status, delta=delta, notes=notes)


def _pick_group(computed: dict[str, Any], group: str | None) -> tuple[Any, str]:
    if group is None:
        return None, f"the test returns one value per group ({', '.join(list(computed)[:8])}) but no group was named"
    for k, v in computed.items():
        if k.strip().casefold() == group.strip().casefold():
            return v, ""
    want = _group_key(group)  # 'P=1' for the group keyed '1', 'Stage II' for 'stage ii', '2.0' for '2'
    hits = [v for k, v in computed.items() if _group_key(str(k)) == want]
    if len(hits) == 1:
        return hits[0], ""
    # prose names a group in its own words ('ovarian cancers' for the data's 'Ovary'): every word of exactly one
    # computed label must share a stem with a word of the printed name; two candidates leave it unassessable
    hits = [k for k in computed if _words_named(str(k), group)]
    if len(hits) == 1:
        return computed[hits[0]], f"printed group {group!r} read as {hits[0]!r}; "
    return None, f"group {group!r} not among computed groups {list(computed)[:12]}"


_WORD = re.compile(r"[^\W\d_]{3,}")
STEM = 4  # 'ovar(ian)' and 'ovar(y)', 'pancrea(tic)' and 'pancrea(s)'


def _same_stem(a: str, b: str) -> bool:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= min(STEM, len(a), len(b)) and n >= min(len(a), len(b)) - 3


NEGATIONS = frozenset({"non", "not", "no", "without", "negative", "absent", "never", "none", "anti", "un"})


def _negated(text: str) -> bool:
    return bool(set(re.findall(r"[^\W\d_]+", text.casefold())) & NEGATIONS)


def _words_named(label: str, printed: str) -> bool:
    if _negated(label) != _negated(printed):  # 'non-anonymous' is never 'anonymous', 'HPV-negative' never 'HPV'
        return False
    words = _WORD.findall(label.casefold())
    named = _WORD.findall(printed.casefold())
    return bool(words) and all(any(_same_stem(w, p) for p in named) for w in words)


def _group_key(label: str) -> str:
    key = re.sub(r"^\s*[A-Za-z_][\w .]*?\s*[=:]\s*", "", label.strip()).strip().casefold()
    try:
        return repr(float(key.replace(",", "")))
    except ValueError:
        return " ".join(key.split())


def compare_scalar(computed: float, reported: ReportedValue, computed_scale: str = "raw",
                   rel_tol: float = DEFAULT_REL_TOL) -> tuple[str, float | None, str]:
    kinds = {computed_scale, reported.unit}
    if "count" in kinds and kinds & {"proportion", "percent"}:
        # a rate can never equal a count: the test was bound to the wrong printed number
        return "unassessable", None, (f"not comparable: the test computes a {computed_scale} but the printed "
                                              f"{reported.text!r} is a {reported.unit}")
    status, delta, note = _compare_scalar(computed, reported, computed_scale, rel_tol)
    # A test that returns a fraction for a printed percent (0.0408 vs "4.1%", 0.9914 vs ">99%"), whether it left the
    # scale "raw" or declared "percent" and forgot the factor 100, is a unit slip in the test, not a finding about the
    # paper: try the proportion reading before reporting a mismatch. The literal reading wins whenever it matches; a
    # genuinely different number still fails.
    if status == "mismatch" and computed_scale in ("raw", "percent") and reported.unit == "percent" and abs(computed) <= 1:
        alt = _compare_scalar(computed, reported, "proportion", rel_tol)
        if alt[0] in ("exact_match", "tolerance_match", "direction_reversed"):
            return alt[0], alt[1], alt[2] + " (the test returned a raw fraction; read as a proportion of the printed percent)"
    return status, delta, note


def _compare_scalar(computed: float, reported: ReportedValue, computed_scale: str,
                    rel_tol: float) -> tuple[str, float, str]:
    factor = _scale_factor(computed_scale, reported.unit)
    rep = reported.value * factor
    half = half_unit(reported.text, reported.value)
    note = ""
    if half is None:
        half = _float_half(reported.value)
        note = f"printed text {reported.text!r} does not show {reported.value}; precision taken from the value. "
    half *= factor
    delta = computed - rep
    tol = half * (1 + 1e-9) + _EPS
    rel = reported.relation
    if rel in ("<", "<=", ">", ">="):
        ok = {"<": computed < rep, "<=": computed <= rep + tol, ">": computed > rep, ">=": computed >= rep - tol}[rel]
        return ("exact_match" if ok else "mismatch"), delta, note + f"bound check: {computed:.6g} {rel} {rep:.6g} is {ok}"
    if abs(delta) <= tol:
        return "exact_match", delta, note + f"{computed:.6g} rounds to the printed {reported.text!r}"
    refused = no_tolerance(computed, rep, reported, computed_scale)
    near = abs(delta) <= max(2 * half, rel_tol * abs(rep)) + _EPS
    if near and not refused:
        return "tolerance_match", delta, note + f"{computed:.6g} is close to {rep:.6g} but does not round to {reported.text!r}"
    if (approximate(reported) and abs(delta) <= APPROX_REL_TOL * abs(rep) + tol
            and not (refused and value_kind(reported) == "p_value")):  # a hedged count may be approximate; a p-value never crosses
        return "tolerance_match", delta, note + (f"{computed:.6g} is within {APPROX_REL_TOL:.0%} of {rep:.6g}, and the paper "
                                                 f"prints {reported.text!r} as an approximate value")
    if near:
        note += f"{computed:.6g} is close to {rep:.6g}, but {refused}; "
    if rep != 0 and abs(computed + rep) <= tol:
        return "direction_reversed", delta, note + f"{computed:.6g} has the opposite sign of the printed {reported.text!r}"
    if computed_scale == "raw" and rep > 0 and computed > 0 and abs(1.0 / computed - rep) <= tol:
        return "direction_reversed", delta, note + f"1/{computed:.6g} matches {reported.text!r}: the ratio is inverted"
    return "mismatch", delta, note + f"{computed:.6g} vs printed {reported.text!r} (= {rep:.6g} on the computed scale)"


P_THRESHOLDS = (0.1, 0.05, 0.01, 0.005, 0.001, 0.0001)  # conventional significance levels


def no_tolerance(computed: float, rep: float, reported: ReportedValue, computed_scale: str) -> str | None:
    """Why a value just outside the printed precision may not pass as close, or None when it may.

    What counts as close depends on the quantity, not on one percentage. Every value must round to the printed digits
    to match exactly. Beyond that, a continuous estimate (a mean, a slope, a percentage) may be one unit of the last
    printed digit (or 1%) off and still be reported as close. A p-value may not: one on the other side of a
    conventional significance level (0.049 printed, 0.0504 recomputed) changes the paper's conclusion. Nor may a
    count: each unit is an observation, so 2,410 is not 2,434 (a count the paper itself prints as approximate is
    judged as approximate)."""
    if value_kind(reported) == "p_value":
        for t in P_THRESHOLDS:
            if (computed - t) * (rep - t) < 0 or (rep == t and computed > t):
                return f"a p-value on the other side of the {t:g} significance level is not close"
    if "count" in (computed_scale, reported.unit):
        return "a count must match exactly (each unit is an observation)"
    return None


def approximate(reported: ReportedValue) -> bool:
    """The paper prints the value as approximate: relation '~' or a hedge word before the number."""
    return reported.relation == "~" or bool(_HEDGE.search(" " + reported.text))


COMPLEMENT = "complement"
UNIT_SCALE = "unit scale"


def unit_note(computed: float, reported: ReportedValue, computed_scale: str, rel_tol: float) -> str | None:
    """A failed value that matches after a metric prefix change (48000 against 'better than 50 nm' read in pm).

    Data files often store a quantity in another unit than the text prints (nm and um, ms and s, mg and g). A match
    after multiplying by a power of 1000 says the test read the data in another unit, not that the paper is wrong.
    Proportions and percents are left to the percent logic.
    """
    if computed == 0 or reported.value in (None, 0) or reported.unit in ("percent", "proportion"):
        return None
    if reported.relation in ("<", "<=", ">", ">=") and not re.search(r"\d\s*[A-Za-zµμ]", reported.text):
        return None  # any value scaled far enough passes an inequality: only a bound that prints its unit qualifies
    for k in (3, -3, 6, -6, 9, -9):
        status, _, note = compare_scalar(computed * 10.0 ** k, reported, computed_scale, rel_tol)
        if status in ("exact_match", "tolerance_match"):
            return (f"{UNIT_SCALE}: the test computed {computed:.6g}, which agrees with the printed {reported.text!r} after "
                    f"scaling by 10^{k} ({note}); the data most likely store the quantity in another unit")
    return None


def complement_note(computed: float, reported: ReportedValue, computed_scale: str, rel_tol: float) -> str | None:
    """A failed proportion whose complement (1 - p) agrees with the printed value.

    A test that computes the false-positive rate where the paper prints specificity, or mortality where it prints
    survival, has computed the complementary event: that says nothing about the paper. Only proportions and percents
    qualify, so a count or a raw statistic is never reinterpreted.
    """
    if reported.unit not in ("percent", "proportion"):
        return None
    if computed_scale == "proportion" or (computed_scale == "raw" and 0 <= computed <= 1):
        whole, scale = 1.0, "proportion"
    elif computed_scale == "percent" and 0 <= computed <= 100:
        whole, scale = 100.0, "percent"
    else:
        return None
    status, _, note = compare_scalar(whole - computed, reported, scale, rel_tol)
    if status not in ("exact_match", "tolerance_match"):
        return None
    return (f"{COMPLEMENT}: the test computed {computed:.6g}, whose complement {whole - computed:.6g} agrees with the "
            f"printed {reported.text!r} ({note}); the test most likely computed the complementary event")


def _compare_vector(receipt: ExecutionReceipt, reported: ReportedValue, store: EvidenceStore | None) -> ComparisonResult:
    comp = receipt.computed_value
    if reported.column is None or store is None:
        return _result(receipt, reported, "unassessable", notes="vector result needs a reported column and the evidence store")
    try:
        table = load_table(store, reported.column.table)
        rep_vals, counts = table.numeric(reported.column.column, "exclude_qualified")
    except TableError as exc:
        return _result(receipt, reported, "unassessable", notes=f"reported column unreadable: {exc}")
    by_row = dict(zip(table.row_numbers, rep_vals))
    pairs = []
    missing = 0
    for row, c in zip(comp["row_numbers"], comp["values"]):
        r = by_row.get(row)
        if r is None or r != r:
            continue
        if c is None:
            missing += 1
            continue
        pairs.append((row, float(c), float(r)))
    if not pairs:
        return _result(receipt, reported, "unassessable", notes="no rows with both a computed and a reported value")
    n_match = n_rev = n_zero = 0
    worst = 0.0
    bad = []
    for row, c, r in pairs:
        tol = _float_half(r) * (1 + 1e-9) + _EPS
        d = c - r
        worst = max(worst, abs(d))
        if abs(r) <= tol and abs(c) <= tol:
            n_zero += 1  # zero on both sides: agrees, but says nothing about direction
        elif abs(d) <= tol:
            n_match += 1
        elif abs(c + r) <= tol and r != 0:
            n_rev += 1
        elif len(bad) < 5:
            bad.append(f"row {row}: computed {c:.6g}, reported {r:.6g}")
    n = len(pairs)
    signed = n - n_zero
    summary = {"n_rows_compared": n, "n_match": n_match + n_zero, "n_reversed": n_rev, "n_zero_both": n_zero,
               "n_computed_missing": missing, "first_values": comp["values"][:5]}
    note = (f"{n_match + n_zero}/{n} rows match ({n_zero} are zero on both sides), {n_rev} reversed, {missing} rows not computable; "
            f"reported column qualifier counts {counts}. " + ("; ".join(bad)))
    if signed == 0 or n_match / signed >= VECTOR_MATCH_SHARE:
        status = "exact_match"
    elif n_rev / signed >= VECTOR_MATCH_SHARE:
        status = "direction_reversed"
    else:
        status = "mismatch"
    return _result(receipt, reported, status, summary, worst, note.strip())


NEVER_P_VALUE = {"cohort_count", "grouped_aggregate", "log2_fold_change", "binomial_se", "sum_check", "sign_consistency",
                 "classification_metrics"}
P_VALUE_REPORTS = {"p_value", "f_p_value"}
P_VALUE_NAME = re.compile(r"\bp[\s_-]*val", re.IGNORECASE)  # a script's free-text report name: "two-sided p-value"


def computes_p_value(receipt: ExecutionReceipt) -> bool:
    """Whether a receipt's value may be a p-value: False for operators that never return one and for tests whose
    `report` names another quantity; True when it cannot be told (a formula or a looked-up printed value)."""
    md = receipt.computed_metadata
    op, report = md.get("operation"), md.get("report")
    if op in NEVER_P_VALUE:
        return False
    if op == "python_code":  # a script names its number in free text
        return report is None or bool(P_VALUE_NAME.search(str(report)))
    if report is not None and op not in ("formula", "lookup_value", "erratum_check"):
        return report in P_VALUE_REPORTS
    return True


def compare(receipt: ExecutionReceipt, reported: ReportedValue, *, store: EvidenceStore | None = None,
            alternatives: list[tuple[ExecutionReceipt, str]] = (), rel_tol: float = DEFAULT_REL_TOL) -> ComparisonResult:
    if receipt.status != "ok":
        why = receipt.reason or receipt.stderr or receipt.status
        return _result(receipt, reported, "unassessable", notes=f"execution {receipt.status}: {why}")
    comp = receipt.computed_value
    if isinstance(comp, dict) and "row_numbers" in comp and "values" in comp:
        return _compare_vector(receipt, reported, store)
    if reported.value is None:
        return _result(receipt, reported, "unassessable", notes="a reported column needs a vector result")
    note_prefix = ""
    if isinstance(comp, dict):
        comp, why = _pick_group(comp, reported.group)
        if comp is None:
            return _result(receipt, reported, "unassessable", recomputed=receipt.computed_value, notes=why)
        note_prefix = f"group {reported.group}: {why}"
    if not isinstance(comp, (int, float)) or isinstance(comp, bool) or not math.isfinite(comp):
        return _result(receipt, reported, "unassessable", recomputed=comp, notes="computed value is not a finite number")
    scale = receipt.computed_metadata.get("scale", "raw")
    pv = receipt_pvalue(receipt)
    if pv is not None and not note_prefix and value_kind(reported) == "p_value" and pv != float(comp):
        # a printed p-value bound to a test that returns its statistic (t, rho, chi-square): the test also computed
        # its p-value, which is the number to compare; the statistic never is
        status, delta, notes = compare_scalar(pv, reported, "raw", rel_tol)
        return _result(receipt, reported, status, pv, delta,
                       f"{OWN_P} {pv:.4g} (the test reports its statistic, {float(comp):.6g}); {notes}")
    if value_kind(reported) == "p_value" and not 0 <= float(comp) <= 1:
        # a printed p-value bound to a test that computes something else (a t statistic from coefficient / SE) with no
        # p-value of its own: a p-value lies between 0 and 1, so the two cannot be compared
        return _result(receipt, reported, "unassessable", comp, None,
                       f"not comparable: the printed {reported.text!r} is a p-value, which lies between 0 and 1, and the "
                       f"test computes another quantity ({float(comp):.6g}, such as its statistic) with no p-value of its own")
    if value_kind(reported) == "p_value" and not computes_p_value(receipt):
        # a printed p-value bound to a test whose value is a rate, a mean or a statistic (seen live: a 'P < 10^-N' bound
        # graded against a median rate): a p-value is compared only with a p-value
        what = receipt.computed_metadata.get("report") or receipt.computed_metadata.get("operation") or "another quantity"
        return _result(receipt, reported, "unassessable", comp, None,
                       f"not comparable: the printed {reported.text!r} is a p-value, and the test computes a {what} "
                       f"({float(comp):.6g}), not a p-value")
    status, delta, notes = compare_scalar(float(comp), reported, scale, rel_tol)
    if status in ("mismatch", "direction_reversed"):
        flipped = complement_note(float(comp), reported, scale, rel_tol) or unit_note(float(comp), reported, scale, rel_tol)
        if flipped:
            return _result(receipt, reported, "unassessable", comp, delta, f"{flipped} [{status}: {note_prefix}{notes}]")
    if status in ("mismatch", "direction_reversed") and store is not None:
        elsewhere = wrong_cell(receipt, reported, store) or printed_elsewhere(float(comp), reported, scale, store)
        if elsewhere:
            return _result(receipt, reported, "unassessable", comp, delta, f"{elsewhere} [{status}: {note_prefix}{notes}]")
    if status in ("mismatch", "direction_reversed") and alternatives:
        for alt, label in alternatives:
            alt_res = compare(alt, reported, store=store, rel_tol=rel_tol)
            if alt_res.match_status in ("exact_match", "tolerance_match"):
                return _result(receipt, reported, "compatible_under_assumption", comp, delta,
                               note_prefix + notes + f"; reproduced only under the alternative {alt.test_id} ({label}): {alt_res.notes}")
    return _result(receipt, reported, status, comp, delta, note_prefix + notes)


GROUP_WORDS = " read as "
GROUP_READ = "group read from words"


def _unconfirmed_word_groups(results: list[ComparisonResult]) -> None:
    """A failed value whose printed group was matched to a computed group by its words alone, with nothing to confirm
    the reading.

    When another printed value of the same test matches at printed precision, the test is shown to compute what the
    printed groups describe, and a failure in a sibling group counts like any other. When none matches, a failure is
    as likely a misread group ('Antofagasta 50-54' read as the whole city) as an error in the paper: it is set aside,
    with the discrepancy kept in the note."""
    if any(r.match_status in MATCHED for r in results):
        return
    for i, res in enumerate(results):
        if res.match_status in ("mismatch", "direction_reversed") and GROUP_WORDS in res.notes:
            results[i] = res.model_copy(update={"match_status": "unassessable", "notes": (
                f"{GROUP_READ}: the printed group was matched to a computed group by its words only, and no other "
                f"value of this test confirms that reading, so the failure may come from reading the wrong group. "
                f"Not a finding about the paper. [{res.match_status}: {res.notes}]")})


OWN_P = "compared with the test's own p-value"


def receipt_pvalue(receipt: ExecutionReceipt) -> float | None:
    """The p-value a statistical test recorded beside its result (scipy's own), or None."""
    md = receipt.computed_metadata or {}
    for key in ("test", "binomial_test"):
        block = md.get(key)
        if isinstance(block, dict) and isinstance(block.get("pvalue"), (int, float)) and not isinstance(block["pvalue"], bool):
            v = float(block["pvalue"])
            return v if math.isfinite(v) else None
    return None


WRONG_CELL = "wrong cell"
MAX_CELL_SCAN = 3_000_000


def _describe(store: EvidenceStore, cell: str) -> str:
    labels = cell_labels(store, cell)
    parts = [f"row {labels['row_label']!r}" if "row_label" in labels else "", f"column {labels['column_header']!r}" if "column_header" in labels else ""]
    inner = ", ".join(p for p in parts if p)
    return f"{cell} ({inner})" if inner else cell


def wrong_cell(receipt: ExecutionReceipt, reported: ReportedValue, store: EvidenceStore) -> str | None:
    """A test that read one cell and disagrees with the printed value, while that value sits in another cell of the
    same table, most likely read the wrong cell (a shifted row or column): that says nothing about the paper. Returns
    the explanation, or None. Only single-cell lookups qualify; computed results are never second-guessed this way."""
    if receipt.computed_metadata.get("operation") not in ("lookup_value", "erratum_check") or reported.value is None:
        return None
    cell = receipt.computed_metadata.get("cell")
    if not cell or "!" not in cell:
        return None
    try:
        table = load_table(store, cell.rpartition("!")[0])
    except (TableError, KeyError, FileNotFoundError, ValueError, IndexError):
        return None
    if table.df.size > MAX_CELL_SCAN:
        return None
    others = [a for a in (cell_anchor_of(table, r, c) for r, c in cells_printing(table, reported.value, reported.unit, reported.text))
              if a and a != cell]
    if not others:
        return None
    more = f" and {len(others) - 1} other cell(s)" if len(others) > 1 else ""
    return (f"{WRONG_CELL}: the test read {_describe(store, cell)}, but the printed {reported.text!r} appears in the same "
            f"table at {_describe(store, others[0])}{more}. The test most likely read the wrong cell. Not a finding about the paper.")


ELSEWHERE = "printed elsewhere"
PAGE_TYPES = ("pdf_text", "pdf_vision")
MIN_SIGNIFICANT = 3


def printed_elsewhere(computed: float, reported: ReportedValue, scale: str, store: EvidenceStore) -> str | None:
    """A failed result that the paper itself prints, for another row, column or quantity, is a test that computed a
    neighbouring quantity (a data file whose column labels are shifted against the paper's, the wrong row of a
    table), not a wrong number in the paper. Returns the explanation, or None.

    The recomputed value is rounded to the printed value's precision and looked for in the paper's pages. Only
    non-integer numbers with at least three significant digits qualify, so that a match is not a coincidence; the
    printed value's own number never counts."""
    if reported.value is None or reported.relation not in ("=", "~"):
        return None
    m = next((m for m in re.finditer(r"\d+(?:\.(\d+))?", reported.text or "")
              if math.isclose(float(m.group(0)), abs(reported.value), rel_tol=1e-9)), None)
    decimals = len(m.group(1) or "") if m else 0
    if not decimals:
        return None
    shown = f"{abs(computed / _scale_factor(scale, reported.unit)):.{decimals}f}"
    if len(shown.replace(".", "").lstrip("0")) < MIN_SIGNIFICANT or float(shown) == abs(reported.value):
        return None
    index = store.indexes.get((reported.anchor or "").partition(":")[0])
    if index is None:
        return None
    body = shown[1:] if shown.startswith("0.") else re.escape(shown)
    pattern = re.compile((r"(?<![\d.])0?" + re.escape(body) if shown.startswith("0.") else r"(?<![\d.])" + body) + r"(?!\d)")
    for a in index.anchors:
        if a.source_type not in PAGE_TYPES:
            continue
        hit = pattern.search(a.content_excerpt or "")
        if hit:
            text = a.content_excerpt
            around = " ".join(text[max(0, hit.start() - 60):hit.end() + 20].split())
            return (f"{ELSEWHERE}: the recomputed {shown} does not match the printed {reported.text!r}, but the paper prints "
                    f"{shown} at {a.anchor_id} (\"...{around}...\"). The test most likely computed a neighbouring quantity "
                    f"(a shifted column, row or label). Not a finding about the paper.")
    return None


AMBIGUOUS = "ambiguous binding"
MATCHED = ("exact_match", "tolerance_match", "compatible_under_assumption")


def _canonical(rv: ReportedValue) -> tuple[float, float]:
    """The printed number and its half-unit precision, with percents read as proportions."""
    half = half_unit(rv.text, rv.value)
    if half is None:
        half = _float_half(rv.value)
    factor = 0.01 if rv.unit == "percent" else 1.0
    return rv.value * factor, half * factor


def _same_number(a: ReportedValue, b: ReportedValue) -> bool:
    (va, ha), (vb, hb) = _canonical(a), _canonical(b)
    return abs(va - vb) <= (ha + hb) * (1 + 1e-9) + _EPS


def is_ambiguous(cmp: ComparisonResult) -> bool:
    return cmp.match_status == "unassessable" and cmp.notes.startswith(AMBIGUOUS)


def compare_bound(receipt: ExecutionReceipt, values: list[ReportedValue], *, store: EvidenceStore | None = None,
                  alternatives: list[tuple[ExecutionReceipt, str]] = (), context: str = "",
                  claim_values: list[ReportedValue] = (), rel_tol: float = DEFAULT_REL_TOL,
                  assumptions: list[str] = ()) -> list[ComparisonResult]:
    """Compare every printed value bound to one test.

    One recomputed number can equal at most one of several different printed numbers. When a test that returns a
    single number (or one number per group) is bound to printed numbers that differ from each other, the extra
    bindings are the compiler's mistake, not findings about the paper: their mismatches become 'unassessable'
    with an 'ambiguous binding' note. This covers a stage-II median bound to the stage-I, II and III figures, or a
    total bound to each of its parts. Bounds ('<0.05'), erratum pairs (original/corrected) and reported columns
    are left as compared.
    """
    results = [compare(receipt, rv, store=store, alternatives=alternatives, rel_tol=rel_tol) for rv in values]
    per_group = isinstance(receipt.computed_value, dict)
    siblings: dict[str, list[int]] = {}
    for i, (rv, res) in enumerate(zip(values, results)):
        if rv.value is None or rv.role != "claimed" or rv.relation not in ("=", "~"):
            continue
        if res.match_status not in MATCHED + ("mismatch", "direction_reversed"):
            continue  # already set aside (a count bound to a percent, a group the test does not compute)
        if not isinstance(res.recomputed_value, (int, float)) or isinstance(res.recomputed_value, bool):
            continue
        siblings.setdefault((rv.group or "").strip().casefold() if per_group else "", []).append(i)
    _bounds_beside_a_match(values, results, per_group)
    _unconfirmed_word_groups(results)
    _significance_keys(values, results, store)
    if context:
        _decrease_magnitudes(receipt, values, results, context, rel_tol)
    _share_of_printed_count(receipt, values, results, context, rel_tol)
    _another_sample(receipt, values, results, store)
    _printed_as_p_value(receipt, values, results, store)
    _range_endpoints(receipt, values, results, store)
    _range_over_groups(receipt, values, results, store)
    _grid_inputs(receipt, values, results, store)
    _printed_as_input(receipt, values, results)
    _within_printed_range(receipt, values, results)
    _names_a_category(values, results, claim_values)
    _unprinted_denominator(receipt, values, results, store, context)
    _unit_prefix_slip(receipt, values, results)
    _round_figure(receipt, values, results)
    _reweighted_mean(receipt, values, results)
    _declared_departure(assumptions, results)
    _complete_cases(receipt, values, results)
    for idx in siblings.values():
        distinct = any(not _same_number(values[a], values[b]) for n, a in enumerate(idx) for b in idx[n + 1:])
        if not distinct:
            continue
        texts = ", ".join(repr(values[i].text) for i in idx)
        matched = [repr(values[i].text) for i in idx if results[i].match_status in MATCHED]
        for i in idx:
            res = results[i]
            if res.match_status not in ("mismatch", "direction_reversed"):
                continue
            why = (f"it matches {', '.join(matched)}, so {values[i].text!r} describes a different quantity" if matched
                   else "it matches none of them, and which one it recomputes cannot be told")
            note = (f"{AMBIGUOUS}: the test returns one number ({res.recomputed_value:.6g}) but is bound to "
                    f"{len(idx)} different printed numbers ({texts}); {why}. Not a finding about the paper. "
                    f"[{res.match_status}: {res.notes}]")
            results[i] = res.model_copy(update={"match_status": "unassessable", "notes": note})
    _another_number_of_the_claim(receipt, values, results, claim_values)
    _model_written_code(receipt, values, results)
    return results


CODE_NOTE = ("not counted against the claim: the value was computed by a script the compiler wrote, and a script can "
             "misread the paper's method in ways no check here catches, so it may confirm a printed value but never refute it")


CODE_P_NOTE = ("the value is a p-value, and nothing here establishes that the script's statistical test, sidedness (one- "
               "or two-sided) and sample or denominators are the paper's")
CODE_P_MATCH = "consistent but not counted"


def _model_written_code(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """Confirm-only lane for checked code (operation python_code). A failed comparison never counts against the claim:
    it becomes unassessable and is reported as an unconfirmed discrepancy. A p-value is stricter still: whether two
    p-values come from the same procedure (test, sidedness, sample) cannot be told from the numbers, and the script's
    own name for its result is no evidence of it, so a script's p-value neither refutes nor verifies a printed one; a
    match is noted, never counted."""
    if receipt.computed_metadata.get("operation") != "python_code" and receipt.lane != "checked_code":
        return
    for i, (rv, res) in enumerate(zip(values, results)):
        p_value = value_kind(rv) == "p_value"
        if res.match_status in ("mismatch", "direction_reversed"):
            extra = f"; {CODE_P_NOTE}" if p_value else ""
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"{CODE_NOTE}{extra}; recomputed {res.recomputed_value!r} [{res.match_status}: {res.notes}]")[:900]})
        elif p_value and res.match_status in MATCHED:  # a bound ("P < 0.001") that holds is graded a match too
            got = res.recomputed_value
            shown = f"{got:.4g}" if isinstance(got, (int, float)) and not isinstance(got, bool) else repr(got)
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"{CODE_P_MATCH}: a script the compiler wrote computed {shown}, in line with the printed {rv.text!r}, "
                f"but {CODE_P_NOTE}, so it does not verify it [{res.match_status}: {res.notes}]")[:900]})


def _significant(text: str) -> int:
    m = re.search(r"\d[\d,]*(?:\.\d+)?|\.\d+", text or "")
    return len(m.group(0).replace(",", "").replace(".", "").lstrip("0")) if m else 0


def _another_number_of_the_claim(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                                 claim_values: list[ReportedValue]) -> None:
    """A failed value whose recomputed number rounds exactly to another number the same claim prints: the test
    computed that other quantity, and binding it to this number is the compiler's slip.

    Seen live: a test averaging ten printed MSE values (0.00223) was bound to the SD printed beside the mean,
    '0.0022 (0.0004)', while the mean itself was left unbound. One recomputed number can equal at most one of the
    claim's different printed numbers, as within one test's bindings. Only an exact rounding match to a number with
    at least two significant digits counts, so that a coincidence does not set a real failure aside."""
    scale = receipt.computed_metadata.get("scale", "raw")
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed") or rv.role != "claimed":
            continue
        comp = res.recomputed_value
        if not isinstance(comp, (int, float)) or isinstance(comp, bool) or not math.isfinite(comp):
            continue
        for other in claim_values:
            if (other is rv or other.value is None or other.role != "claimed" or other.relation not in ("=", "~")
                    or _same_number(other, rv) or _significant(other.text) < 2 or value_kind(other) != value_kind(rv)):
                continue
            if _compare_scalar(float(comp), other, scale, DEFAULT_REL_TOL)[0] == "exact_match":
                results[i] = res.model_copy(update={"match_status": "unassessable", "notes": (
                    f"{AMBIGUOUS}: the recomputed {float(comp):.6g} rounds to {other.text!r}, another number this claim "
                    f"prints, so the test computes that quantity and its binding to {rv.text!r} is the compiler's slip. "
                    f"Not a finding about the paper. [{res.match_status}: {res.notes}]")})
                break


_P_VALUE = re.compile(r"(?i)\bp\s*(?:-?\s*values?)?\s*[<=>≤≥]")


ERRATUM_ROLES = ("corrected", "original")


def value_kind(rv: ReportedValue) -> str:
    """'p_value' for a printed p-value, else the printed unit (count, percent, proportion, raw)."""
    return "p_value" if _P_VALUE.search(rv.text or "") else (rv.unit or "raw")


def _bounds_beside_a_match(values: list[ReportedValue], results: list[ComparisonResult], per_group: bool) -> None:
    """A failed value bound next to a different printed number the test matched.

    A test returns one number. When it matches one printed value, a failed bound beside it ('rho > 0.96, P < 0.001')
    or a failed value of another kind ('P < 0.001' matched, '7 of 99' failed: a count is not a p-value) describes a
    different quantity, so it is set aside as a binding slip rather than counted against the paper."""
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed") or rv.value is None or rv.role in ERRATUM_ROLES:
            continue  # an erratum's corrected/original pair is judged by the erratum rules
        if res.notes.startswith(OWN_P):
            continue  # a test's statistic and its own p-value are both its results: neither is a binding slip
        same_group = [j for j, other in enumerate(values) if j != i and (not per_group or
                      (other.group or "").strip().casefold() == (rv.group or "").strip().casefold())]
        bound = rv.relation in ("<", "<=", ">", ">=")
        matched = [j for j in same_group if results[j].match_status in MATCHED and values[j].value is not None
                   and values[j].role not in ERRATUM_ROLES and not _same_number(values[j], rv)
                   and not results[j].notes.startswith(OWN_P) and (bound or value_kind(values[j]) != value_kind(rv))]
        if matched:
            texts = ", ".join(repr(values[j].text) for j in matched)
            what = "the bound" if bound else "the value of another kind"
            note = (f"{AMBIGUOUS}: the test matches {texts}, so {what} {rv.text!r} bound to the same test describes a "
                    f"different quantity. Not a finding about the paper. [{res.match_status}: {res.notes}]")
            results[i] = res.model_copy(update={"match_status": "unassessable", "notes": note})


SIG_KEY = "significance key"
_STARS = re.compile(r"[*∗⁎†‡§]+\s*$")


def significance_key(rv: ReportedValue, store: EvidenceStore | None) -> bool:
    """True when a printed p-value only defines a star in a figure or table key ('***P = 0.001, *P = 0.05').

    Such a key says what a star means; it is not a p-value reported for any one result. Every place the text is
    printed at its anchor must carry a star (or dagger) right before it."""
    if store is None or value_kind(rv) != "p_value" or not rv.anchor:
        return False
    anchor = store.resolve(rv.anchor)
    if anchor is None:
        return False
    text = " ".join((anchor.content_excerpt or "").split())
    pattern = r"\s*".join(re.escape(part) for part in (rv.text or "").split())
    hits = [m.start() for m in re.finditer(pattern, text, flags=re.IGNORECASE)] if pattern else []
    return bool(hits) and all(_STARS.search(text[max(0, h - 4):h]) for h in hits)


def _significance_keys(values: list[ReportedValue], results: list[ComparisonResult], store: EvidenceStore | None) -> None:
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status in ("mismatch", "direction_reversed") and significance_key(rv, store):
            note = (f"{SIG_KEY}: {rv.text!r} is printed with a star, as the key that says what a star means in a figure "
                    f"or table; it is not a p-value reported for this result. Not a finding about the paper. "
                    f"[{res.match_status}: {res.notes}]")
            results[i] = res.model_copy(update={"match_status": "unassessable", "notes": note})


_DECREASE = re.compile(r"(?i)\b(reduc\w*|decreas\w*|lower\w*|declin\w*|drop\w*|fell|fall\w*|less|fewer|loss|lost|"
                       r"shr[ia]nk\w*|smaller|below|down|cut|uptake\w*|consum\w*|absor\w*|remov\w*|deplet\w*)\b")


def _strings(obj) -> list[str]:
    """Every string value (not key) in nested metadata: the column names and labels a test used."""
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, (list, tuple)):
        return [s for v in obj for s in _strings(v)]
    return []


def _clause_start(text: str, at: int) -> int:
    """Where to start looking for the words that describe the number at `at`: 80 characters back, or further back to
    the start of its sentence (at most 200), so that 'DIC uptake increased ... steepest for S. latissima (0.30' keeps
    its subject. 'S. latissima' and '0.30' are not sentence ends."""
    lo = max(0, at - 200)
    ends = [lo + m.end() for m in re.finditer(r"[.;!?]\s+(?=[A-Z(\"'])", text[lo:at])]
    return max(0, min(at - 80, ends[-1] if ends else lo))


DESCRIPTIVE_STATS = {"mean", "median", "sd", "var", "sem"}
_N_EQUALS = re.compile(r"(?<![A-Za-z])[nN]\s*=\s*(\d{1,3}(?:,\d{3})+|\d+)(?![\d.,])")
_N_HEADER = re.compile(r"(?im)(?:^|[\s(|])[nN](?=[\s)|]+(?:mean|median|mdn|m|average|sd|s\.d\.)\b)")
_NUMBER_TOKEN = re.compile(r"[-−]?\d[\d,]*(?:\.\d+)?")


def printed_sample_size(text: str, at: int) -> int | None:
    """The sample size the paper prints for the number at `text[at]`: 'n = K' earlier in its sentence, or, in a table
    whose header has an n column beside the statistics ('n  mean  SD'), the integer printed just before it in its row."""
    sentence = text[_clause_start(text, at):at]
    found = list(_N_EQUALS.finditer(sentence))
    if found:
        return int(found[-1].group(1).replace(",", ""))
    if not _N_HEADER.search(text):
        return None
    line_start = text.rfind("\n", 0, at) + 1
    tokens = _NUMBER_TOKEN.findall(text[line_start:at])
    if tokens and re.fullmatch(r"\d[\d,]*", tokens[-1]):
        k = int(tokens[-1].replace(",", ""))
        return k if k >= 2 else None
    return None


def _another_sample(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                    store: EvidenceStore | None) -> None:
    """A descriptive statistic recomputed over a different number of rows than the sample size the paper prints for
    it measures another sample or another unit of analysis (every observation where the paper summarises one value
    per participant, or the reverse), so it cannot contradict the printed value."""
    md = receipt.computed_metadata
    if store is None or md.get("operation") != "grouped_aggregate" or md.get("statistic") not in DESCRIPTIVE_STATS \
            or md.get("aggregation", "overall") != "overall" or not isinstance(md.get("n_used"), int):
        return
    rows = md["n_used"]
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed"):
            continue
        anchor = store.resolve(rv.anchor)
        text = anchor.content_excerpt if anchor is not None else ""
        sizes = {k for k in (printed_sample_size(text, m.start()) for m in re.finditer(re.escape(rv.text), text)) if k}
        if not sizes or rows in sizes:
            continue
        k = min(sizes)
        results[i] = res.model_copy(update={"match_status": "unassessable", "notes": (
            f"not comparable: the paper prints n = {k} for {rv.text!r}, and the test computed its {md['statistic']} over "
            f"{rows} rows, so it measured a different sample or unit of analysis (for example every observation where "
            f"the paper summarises one value per participant); recomputed {res.recomputed_value:.6g}. "
            + res.notes).strip()})


_P_BEFORE = re.compile(r"(?i)\bp(?:\s*-?\s*values?)?\s*[<=>\u2264\u2265]\s*$")


def printed_pattern(printed: str) -> re.Pattern[str]:
    """A pattern for a printed number as the extracted page may spell it: any dash or minus sign, any spacing."""
    parts = []
    for ch in printed.strip():
        parts.append(r"[-\u2212\u2013\u2010]" if ch in "-\u2212\u2013\u2010" else r"\s*" if ch.isspace() else re.escape(ch))
    return re.compile("".join(parts))


def _printed_as_p_value(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                        store: EvidenceStore | None) -> None:
    """A printed number the page labels as a p-value ('P <' just before it) though the compiler recorded only the
    number ('10-96'), bound to a test whose value is not a p-value (a rate, a mean): the two cannot be compared."""
    if store is None or computes_p_value(receipt):
        return
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed") or value_kind(rv) == "p_value" or not rv.text:
            continue
        anchor = store.resolve(rv.anchor)
        text = anchor.content_excerpt if anchor is not None else ""
        if not any(_P_BEFORE.search(text[max(0, m.start() - 16):m.start()]) for m in printed_pattern(rv.text).finditer(text)):
            continue
        what = receipt.computed_metadata.get("report") or receipt.computed_metadata.get("operation") or "another quantity"
        results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
            f"not comparable: the paper prints {rv.text!r} as a p-value, and the test computes a {what} "
            f"({res.recomputed_value:.6g}), not a p-value")})


_DASH = "[-\u2212\u2013\u2014]"
_NUM = r"[-\u2212]?\d[\d,]*(?:\.\d+)?%?"
ENDPOINT_STATS = {"min", "max", "range"}
ENDPOINT_REPORTS = {"ci_low", "ci_high", "ci_lower", "ci_upper", "or_ci_lower", "or_ci_upper"}


def is_range_endpoint(text: str, printed: str) -> bool:
    """Whether `printed` appears in `text` only as one end of a printed range ('0.0015\u20130.0028', '2 to 5')."""
    hits = list(printed_pattern(printed).finditer(text))
    if not hits:
        return False
    before = re.compile(_NUM + r"\s*(?:" + _DASH + r"|to)\s*$")
    after = re.compile(r"^\s*(?:" + _DASH + r"|to)\s*" + _NUM)
    return all(before.search(text[max(0, m.start() - 24):m.start()]) or after.search(text[m.end():m.end() + 24])
               for m in hits)


def computes_endpoint(receipt: ExecutionReceipt) -> bool:
    md = receipt.computed_metadata
    expr = str(md.get("expression", ""))
    return (md.get("operation") in ("lookup_value", "erratum_check") or md.get("report") in ENDPOINT_REPORTS
            or str(md.get("statistic", "")).lower() in ENDPOINT_STATS or "min(" in expr or "max(" in expr)


def _range_endpoints(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                     store: EvidenceStore | None) -> None:
    """A printed number that is one end of a range ('MSE = 0.0015\u20130.0028') bounds a set of values; a test that
    computes one statistic (a mean of ten values) is not comparable with it unless it computes that bound."""
    if store is None or computes_endpoint(receipt):
        return
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed") or rv.relation not in ("=", "~") or not rv.text:
            continue
        anchor = store.resolve(rv.anchor)
        if anchor is None or not is_range_endpoint(anchor.content_excerpt, rv.text):
            continue
        results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
            f"not comparable: the paper prints {rv.text!r} as one end of a range, and the test computes a single "
            f"value ({res.recomputed_value:.6g}), not the range's bound")})


def range_end(text: str, printed: str) -> str | None:
    """'low' or 'high' when every occurrence of `printed` in `text` is that end of a printed range, else None."""
    ends = set()
    for m in printed_pattern(printed).finditer(text):
        if re.match(r"\s*%?\s*(?:" + _DASH + r"|to)\s*" + _NUM, text[m.end():m.end() + 24]):
            ends.add("low")
        elif re.search(_NUM + r"\s*(?:" + _DASH + r"|to)\s*$", text[max(0, m.start() - 24):m.start()]):
            ends.add("high")
        else:
            return None
    return ends.pop() if len(ends) == 1 else None


def _range_over_groups(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                       store: EvidenceStore | None) -> None:
    """A printed range across groups ('69 to 98% for the five cancers') bound to a test that returns one value per
    group: its low end is the smallest group value and its high end the largest. Only a match is taken, since the
    test's set of groups may differ from the paper's; otherwise the value stays unassessable."""
    comp = receipt.computed_value
    if store is None or not isinstance(comp, dict) or not comp:
        return
    nums = {k: float(v) for k, v in comp.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)}
    if len(nums) < 2 or len(nums) != len(comp):
        return
    scale = receipt.computed_metadata.get("scale", "raw")
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status != "unassessable" or "not among computed groups" not in (res.notes or "") or rv.value is None:
            continue
        anchor = store.resolve(rv.anchor)
        end = range_end(anchor.content_excerpt, rv.text) if anchor is not None else None
        if end is None:
            continue
        key = (min if end == "low" else max)(nums, key=nums.get)
        status, delta, note = compare_scalar(nums[key], rv.model_copy(update={"group": None}), scale)
        if status in ("exact_match", "tolerance_match"):
            which = "smallest" if end == "low" else "largest"
            results[i] = res.model_copy(update={"match_status": status, "recomputed_value": nums[key], "delta": delta,
                                                "notes": f"the printed {rv.text!r} is the {end} end of a range across "
                                                         f"groups; the {which} per-group value is {key!r}: {note}"})


_LABEL = re.compile(r"^[A-Za-z][A-Za-z\-+/]{0,11}$")
_BARE_NUMBER = re.compile(r"^[-\u2212]?\d+(?:\.\d+)?$")


def grid_numbers(text: str) -> set[float]:
    """Numbers printed as a block under a row of labels ('Ex In Ast Oli Opc Mic' then 12 numbers): a figure or table
    whose grid the extracted text flattens, so it does not fix which number belongs to which label and row."""
    tokens = text.split()
    out: set[float] = set()
    i = 0
    while i < len(tokens):
        j = i
        while j < len(tokens) and _LABEL.match(tokens[j]):
            j += 1
        k = j
        while k < len(tokens) and _BARE_NUMBER.match(tokens[k]):
            k += 1
        labels, numbers = j - i, k - j
        if labels >= 3 and numbers >= 2 * labels and numbers % labels == 0:
            out |= {float(t.replace("\u2212", "-")) for t in tokens[j:k]}
        i = max(k, i + 1)
    return out


def _grid_inputs(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                 store: EvidenceStore | None) -> None:
    """A failed formula whose printed inputs were read from a flattened grid of numbers (see grid_numbers): another
    reading order of the same block may be the paper's, so the failure does not count; a match still does."""
    md = receipt.computed_metadata
    inputs = md.get("inputs") if md.get("operation") == "formula" else None
    if store is None or not isinstance(inputs, dict) or not inputs:
        return
    grid: set[float] = set()
    prose: list[str] = []
    for a in receipt.input_anchors:
        anchor = store.resolve(a)
        if anchor is not None:
            grid |= grid_numbers(anchor.content_excerpt)
            prose.append(anchor.content_excerpt)
    from_grid = [n for n, v in inputs.items() if isinstance(v, (int, float)) and float(v) in grid]
    if not from_grid:
        return
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed"):
            continue
        results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
            f"not comparable: the inputs {', '.join(from_grid)} were read from a block of numbers printed under a row of "
            f"labels (a flattened figure or table), whose reading order the extracted text does not fix; recomputed "
            f"{res.recomputed_value:.6g}")})


def _printed_as_input(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """A failed formula that takes the printed value itself as one of its inputs (a difference 'study - ref' bound to
    the printed study value) computes another quantity from it, so it cannot contradict that value."""
    md = receipt.computed_metadata
    inputs = md.get("inputs") if md.get("operation") == "formula" else None
    if not isinstance(inputs, dict) or len(inputs) < 2:
        return
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed") or rv.relation not in ("=", "~"):
            continue
        same = [n for n, v in inputs.items() if isinstance(v, (int, float))
                and _compare_scalar(float(v), rv, md.get("scale") or "raw", 0.0)[0] == "exact_match"]
        if same:
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"not comparable: the test takes the printed {rv.text!r} as its input {same[0]!r} and computes another "
                f"quantity from it ({res.recomputed_value:.6g})")})


_PRINTED_RANGE = re.compile(r"^\s*(\d[\d,]*(?:\.\d+)?)\s*%?\s*(?:to|[-\u2013\u2014])\s*(\d[\d,]*(?:\.\d+)?)\s*%?\s*$")


def _within_printed_range(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """A printed value that is itself a range ('12 to 15%', '30\u201340%') is read as its first number; a recomputed value
    inside the range (at the printed precision) agrees with it, so it is a match, not a mismatch against the lower end."""
    scale = receipt.computed_metadata.get("scale") or "raw"
    for i, (rv, res) in enumerate(zip(values, results)):
        m = _PRINTED_RANGE.match(rv.text or "")
        if res.match_status != "mismatch" or rv.relation not in ("=", "~") or not m or res.recomputed_value is None:
            continue
        lo, hi = (float(g.replace(",", "")) for g in m.groups())
        factor = _scale_factor(scale, rv.unit)
        half = (half_unit(m.group(1), lo) or _float_half(lo)) * factor
        if lo > hi or not lo * factor - half <= float(res.recomputed_value) <= hi * factor + half:
            continue
        results[i] = res.model_copy(update={"match_status": "exact_match", "delta": 0.0, "notes": (
            f"{res.recomputed_value:.6g} lies within the printed range {rv.text!r}")})


def _names_a_category(values: list[ReportedValue], results: list[ComparisonResult],
                      claim_values: list[ReportedValue]) -> None:
    """A printed number that is also the label of one of the claim's groups ('28 had P = 2.1', with the group
    'P = 2.1' counted elsewhere) names a category, not a measured value, so a failed comparison against it says
    nothing about the paper."""
    labels = {(cv.group or "").strip() for cv in claim_values if cv.group}
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed") or not rv.text:
            continue
        pat = printed_pattern(rv.text.strip())
        hit = next((g for g in sorted(labels) if pat.search(g) and re.fullmatch(r"[^\d]{0,40}" + pat.pattern + r"[^\d]{0,12}", g)), None)
        if hit:
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"not comparable: the printed {rv.text!r} is the label of the group {hit!r} of this claim, not a "
                f"measured value (recomputed {res.recomputed_value:.6g})")})


def _unprinted_denominator(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                           store: EvidenceStore | None, context: str) -> None:
    """A rate whose denominator is the number of distinct IDs in the table (no explicit denominator) counts only the
    IDs the table lists: an events table (one row per alteration, per visit) leaves out the units with none. When that
    denominator is printed neither beside the value nor in the claim, it is not shown to be the paper's sample, so a
    failed comparison is not a finding about the paper."""
    md = receipt.computed_metadata
    pooled = md.get("pooled") if isinstance(md.get("pooled"), dict) else None
    if (md.get("operation") != "grouped_rate" or not md.get("distinct") or md.get("denominator_given", True)
            or md.get("aggregation") != "pooled" or pooled is None):
        return
    n = pooled.get("n")
    if not isinstance(n, int) or n <= 0:
        return
    shown = re.compile(r"(?<![\d.,])" + str(n) + r"(?![\d]|[.,]\d)")
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("mismatch", "direction_reversed"):
            continue
        anchor = store.resolve(rv.anchor) if store is not None else None
        page = anchor.content_excerpt if anchor is not None else ""
        if shown.search(context or "") or shown.search(page):
            continue
        results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
            f"not comparable: the test's denominator is the {n} distinct {md.get('distinct')} values the table lists, "
            f"a number the paper does not print with this value, so it may not be the paper's sample "
            f"(recomputed {res.recomputed_value:.6g})")})


UNIT_PREFIX_FACTORS = (1e3, 1e6, 1e9, 1e-3, 1e-6, 1e-9)


def _unit_prefix_slip(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """A recomputed value that rounds to the printed one once divided by 1000, a million or a billion (596.9 for a
    printed 0.6) carries a unit-prefix slip in the test (nm for um, mg for g): the units are not the paper's, so the
    failure says nothing about the paper; nor is it a match, since the units were not checked."""
    scale = receipt.computed_metadata.get("scale", "raw")
    for i, (rv, res) in enumerate(zip(values, results)):
        x = res.recomputed_value
        if res.match_status != "mismatch" or rv.relation not in ("=", "~") or rv.value in (None, 0) or value_kind(rv) == "count":
            continue
        if not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x) or x == 0:
            continue
        f = next((f for f in UNIT_PREFIX_FACTORS if _compare_scalar(x / f, rv, scale, 0.0)[0] == "exact_match"), None)
        if f is not None:
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"not comparable: the recomputed {x:.6g} equals the printed {rv.text!r} after a factor of {f:g}, a unit "
                f"prefix the test did not apply (its units are not the paper's)")})


def round_figure_half(text: str) -> float | None:
    """Half the place of the last non-zero digit of a whole number printed with trailing zeros ('200' -> 50, '50' -> 5,
    '1,500' -> 50); None for any other print. Such a figure may be rounded: '200 nm beads' are about 200 nm."""
    m = re.fullmatch(r"\s*(\d{1,3}(?:,\d{3})+|\d+)\s*[^\d]*", text or "")
    if m is None:
        return None
    digits = m.group(1).replace(",", "")
    zeros = len(digits) - len(digits.rstrip("0"))
    return 0.5 * 10 ** zeros if zeros and digits.strip("0") else None


def _round_figure(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """A failed comparison against a round figure ('200 nm', '50 nm') whose recomputed value lies within the figure's
    own rounding (210 and 48): the paper may print a nominal or rounded size, so the failure is not a finding. Counts
    are exact and keep their failure."""
    for i, (rv, res) in enumerate(zip(values, results)):
        x = res.recomputed_value
        if res.match_status != "mismatch" or rv.relation not in ("=", "~") or rv.value is None or value_kind(rv) == "count":
            continue
        if rv.unit in ("percent", "proportion") or not re.search(r"\d\s*[A-Za-zµμ]", rv.text or ""):
            continue  # only a physical quantity printed with its unit ('200 nm', '100 mg'); '40%' means 40
        half = round_figure_half(rv.text)
        if half is None or not isinstance(x, (int, float)) or isinstance(x, bool):
            continue
        if abs(float(x) - rv.value) <= half:
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"not comparable: the printed {rv.text!r} is a round figure (precise to about {half:g}); the recomputed "
                f"{x:.6g} lies within that rounding, so the two neither agree nor disagree")})


def averaged_inputs(expression: str, inputs: dict[str, float]) -> list[str] | None:
    """The inputs a formula averages under weights taken from its other inputs ('(r1*n1 + r2*n2)/N' averages r1 and
    r2): a proper subset of two or more inputs, not all equal, under which the result shifts by c when they all shift
    by c and scales by k when they all scale by k. None when there is no such subset."""
    from itertools import combinations

    from reviewer.execution.operators import safe_eval
    names = [n for n, v in inputs.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]
    if len(names) != len(inputs) or not 3 <= len(names) <= 8:
        return None
    try:
        base = safe_eval(expression, dict(inputs))
    except Exception:  # noqa: BLE001 - an expression we cannot evaluate here is left alone
        return None
    if not math.isfinite(base):
        return None
    def mean_of(subset: tuple[str, ...], point: dict[str, float]) -> bool:
        try:
            at = safe_eval(expression, dict(point))
            shifted = safe_eval(expression, {**point, **{n: point[n] + 1.7 for n in subset}})
            scaled = safe_eval(expression, {**point, **{n: point[n] * 1.3 for n in subset}})
        except Exception:  # noqa: BLE001
            return False
        tol = 1e-6 * max(1.0, abs(at))
        return math.isfinite(at) and abs(shifted - (at + 1.7)) <= tol and abs(scaled - at * 1.3) <= tol

    for size in range(2, len(names)):
        for subset in combinations(names, size):
            if len({inputs[n] for n in subset}) < 2:
                continue
            # the other inputs are weights only if the result stays a mean of the subset when they move as well
            moved = {**inputs, **{n: (inputs[n] * 1.5 if inputs[n] else 1.0) for n in names if n not in subset}}
            if mean_of(subset, inputs) and mean_of(subset, moved):
                return list(subset)
    return None


def _reweighted_mean(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """A formula that averages some of its inputs under weights from its other inputs (group sizes, class counts), with
    the printed value lying between the averaged inputs: the printed value is the same mean under other weights, so the
    failure rests on the weights the test chose, not on the paper's arithmetic."""
    md = receipt.computed_metadata
    expression, inputs = md.get("expression"), md.get("inputs")
    if md.get("operation") != "formula" or not isinstance(expression, str) or not isinstance(inputs, dict):
        return
    scale = md.get("scale") or "raw"
    subset = None
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status != "mismatch" or rv.relation not in ("=", "~") or rv.value is None:
            continue
        subset = subset if subset is not None else (averaged_inputs(expression, inputs) or [])
        if not subset:
            return
        printed = rv.value * _scale_factor(scale, rv.unit)
        lo, hi = min(inputs[n] for n in subset), max(inputs[n] for n in subset)
        if lo < printed < hi:
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"not comparable: the test averages {', '.join(subset)} ({lo:g} to {hi:g}) under weights it chose; the "
                f"printed {rv.text!r} lies between them, so it is the same mean under other weights (recomputed "
                f"{res.recomputed_value:.6g})")})


# a test's own assumption that says it does not do what the paper did
DEPARTURE = re.compile(
    r"(?i)\b(?:rather than|instead of|unlike)\b[^.;,]{0,140}\b(?:as|like) (?:in|by|done (?:in|by)) the (?:paper|authors?|original|study)\b"
    r"|\b(?:differs?|deviates?|departs?)\b[^.;]{0,40}\bfrom (?:the (?:paper|authors?|original|study)|what the (?:paper|authors?))"
    r"(?![^.;]{0,15}\bonly\b)"
    r"|\b(?:used|reported|fitted|applied|included) by the authors?\b[^.;]{0,80}\b(?:is|are) not (?:identifiable|identified|"
    r"available|supplied|included|present|recoverable|in the)")


def declared_departure(assumptions: list[str]) -> str | None:
    """The first assumption in which a test says it departs from the paper's method, or None."""
    return next((a for a in assumptions if DEPARTURE.search(a or "")), None)


def _declared_departure(assumptions: list[str], results: list[ComparisonResult]) -> None:
    """A test whose own assumptions say it departs from the paper's method (another unit of analysis, a covariate the
    files lack) is not the paper's procedure, so its failure is not a finding about the paper."""
    why = declared_departure(list(assumptions or ()))
    if why is None:
        return
    for i, res in enumerate(results):
        if res.match_status in ("mismatch", "direction_reversed"):
            results[i] = res.model_copy(update={"match_status": "unassessable", "delta": None, "notes": (
                f"not comparable: by its own assumption the test departs from the paper's method ({why[:200]}); "
                f"recomputed {res.recomputed_value!r}"[:600])})


def _complete_cases(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult]) -> None:
    """A pooled rate that counted rows with no recorded value in the event's columns as non-events: when the printed
    value is the rate with those rows out of the denominator (complete cases, the usual reading), it reproduces under
    that reading, with the denominator choice documented."""
    md = receipt.computed_metadata
    cc = md.get("pooled_complete_cases")
    if md.get("operation") != "grouped_rate" or md.get("aggregation") != "pooled" or not isinstance(cc, dict):
        return
    rate = cc.get("rate")
    if not isinstance(rate, (int, float)):
        return
    scale = md.get("scale") or "proportion"
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status != "mismatch" or rv.relation not in ("=", "~") or rv.value is None:
            continue
        status, delta, _ = _compare_scalar(float(rate), rv, scale, 0.0)
        if status in ("exact_match", "tolerance_match"):
            results[i] = res.model_copy(update={"match_status": "compatible_under_assumption", "delta": delta, "notes": (
                f"{rate:.6g} ({cc.get('k')}/{cc.get('n')}) "
                f"{'rounds to' if status == 'exact_match' else 'is close to'} the printed {rv.text!r} when rows with no recorded "
                f"value for the event leave the denominator (complete cases); counting them as non-events gives "
                f"{res.recomputed_value:.6g}")})


def _share_of_printed_count(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                            context: str, rel_tol: float) -> None:
    """A share the paper takes of a group it names ('25% of the top 25 features'), computed over every row a table
    lists (6 of 127): the k events the test counted, divided by the printed group size instead, are the paper's share.

    Which group a percentage refers to is part of its definition, and the claim says it; a test that divides by its
    own row count has chosen another reference. A value that reproduces only as k over a count printed in the claim
    (or bound to the same test) is compatible under that reading, never verified by the failed test."""
    md = receipt.computed_metadata
    pooled = md.get("pooled") if md.get("operation") == "grouped_rate" else None
    if not isinstance(pooled, dict):
        return
    k, n = pooled.get("k"), pooled.get("n")
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (k, n)) or k <= 0:
        return
    sizes = {float(rv.value) for rv in values if rv.unit == "count" and rv.value is not None}
    sizes |= {float(x.replace(",", "")) for x in _INTEGER.findall(context or "")}
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status != "mismatch" or rv.unit not in ("percent", "proportion") or rv.relation not in ("=", "~"):
            continue
        for size in sorted(s for s in sizes if s >= k and s != n):
            status, _, note = compare_scalar(k / size, rv, "proportion", rel_tol)
            if status in ("exact_match", "tolerance_match"):
                results[i] = res.model_copy(update={"match_status": "compatible_under_assumption", "notes": (
                    f"{res.notes}; reproduced only as a share of the {size:g} the claim names ({k:g} of {size:g}), "
                    f"not of the {n:g} rows the test counted: {note}")})
                break


_INTEGER = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)(?![\d.,%])")


def _decrease_magnitudes(receipt: ExecutionReceipt, values: list[ReportedValue], results: list[ComparisonResult],
                         context: str, rel_tol: float) -> None:
    """A negative change against an unsigned number the text calls a decrease ('reducing ... by 9%', '0.355 fewer').

    Papers print the size of a change and say its direction in words. When the printed number carries no sign, a
    decrease word stands next to it, and the recomputed value is the same size but negative, the two agree. Uptake,
    consumption, absorption, removal and depletion are decreases of what is measured ('DIC uptake 0.30' for a DIC
    change of -0.307), and the size is held to the same precision rules as any other value."""
    low = context.casefold()
    names = " ".join(_strings({k: v for k, v in receipt.computed_metadata.items()
                               if k not in ("operation", "qualifier_policy", "scale")})).casefold()  # columns, labels
    for i, (rv, res) in enumerate(zip(values, results)):
        if res.match_status not in ("direction_reversed", "mismatch") or not isinstance(res.recomputed_value, (int, float)):
            continue
        if res.recomputed_value >= 0 or re.match(r"\s*[-−+]", rv.text) or rv.relation not in ("=", "~"):
            continue
        at = low.find(rv.text.strip().casefold())
        if at < 0:
            continue
        window = context[_clause_start(context, at): at + len(rv.text) + 40]
        word = _DECREASE.search(window)
        if not word:
            continue
        if word.group(0).casefold()[:5] in names:
            continue  # the computed quantity is itself the reduction or uptake: a negative value is a reversal
        status, delta, note = compare_scalar(-float(res.recomputed_value), rv, receipt.computed_metadata.get("scale", "raw"), rel_tol)
        if status in ("exact_match", "tolerance_match"):
            results[i] = res.model_copy(update={"match_status": status, "delta": delta, "notes": (
                f"the paper prints the size of a decrease ({word.group(0)!r} next to {rv.text!r}); the recomputed change is "
                f"{res.recomputed_value:.6g}, a decrease of {-float(res.recomputed_value):.6g}: {note}")})


def vector_summary(values: list[float | None]) -> dict[str, Any]:
    arr = np.array([v for v in values if v is not None], dtype=float)
    return {"n": int(len(arr)), "min": float(arr.min()) if len(arr) else None, "max": float(arr.max()) if len(arr) else None}
