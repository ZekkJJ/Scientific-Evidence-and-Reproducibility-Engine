"""Pass 4: the trusted comparator. The only code that sees both the recomputed and the reported value.

It judges agreement, never the claim: 'exact_match' means the recomputed value rounds to the
number as printed; 'tolerance_match' means close but not rounding-consistent; 'direction_reversed'
means the sign (or ratio) is flipped; 'compatible_under_assumption' means only an alternative
interpretation (another estimator, denominator or qualifier policy) reproduces the number.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from reviewer.evidence.store import EvidenceStore
from reviewer.execution.receipts import ComparisonResult, ExecutionReceipt, ReportedValue
from reviewer.execution.tables import TableError, load_table
from reviewer.textnorm import half_unit

DEFAULT_REL_TOL = 0.01      # tolerance_match: within 1% relative, or 2x the printed precision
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
    return None, f"group {group!r} not among computed groups {list(computed)[:12]}"


def compare_scalar(computed: float, reported: ReportedValue, computed_scale: str = "raw",
                   rel_tol: float = DEFAULT_REL_TOL) -> tuple[str, float | None, str]:
    kinds = {computed_scale, reported.unit}
    if "count" in kinds and kinds & {"proportion", "percent"}:
        # a rate can never equal a count: the test was bound to the wrong printed number
        return "unassessable", None, (f"not comparable: the test computes a {computed_scale} but the printed "
                                              f"{reported.text!r} is a {reported.unit}")
    status, delta, note = _compare_scalar(computed, reported, computed_scale, rel_tol)
    # A test left on the "raw" scale that returns a fraction for a printed percent (0.0408 vs "4.1%", 0.9914 vs
    # ">99%") is a unit slip in the test, not a finding about the paper: try the proportion reading before
    # reporting a mismatch. The literal reading wins whenever it matches; a genuinely different number still fails.
    if status == "mismatch" and computed_scale == "raw" and reported.unit == "percent" and abs(computed) <= 1:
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
    if abs(delta) <= max(2 * half, rel_tol * abs(rep)) + _EPS:
        return "tolerance_match", delta, note + f"{computed:.6g} is close to {rep:.6g} but does not round to {reported.text!r}"
    if rep != 0 and abs(computed + rep) <= tol:
        return "direction_reversed", delta, note + f"{computed:.6g} has the opposite sign of the printed {reported.text!r}"
    if computed_scale == "raw" and rep > 0 and computed > 0 and abs(1.0 / computed - rep) <= tol:
        return "direction_reversed", delta, note + f"1/{computed:.6g} matches {reported.text!r}: the ratio is inverted"
    return "mismatch", delta, note + f"{computed:.6g} vs printed {reported.text!r} (= {rep:.6g} on the computed scale)"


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
        note_prefix = f"group {reported.group}: "
    if not isinstance(comp, (int, float)) or isinstance(comp, bool) or not math.isfinite(comp):
        return _result(receipt, reported, "unassessable", recomputed=comp, notes="computed value is not a finite number")
    status, delta, notes = compare_scalar(float(comp), reported, receipt.computed_metadata.get("scale", "raw"), rel_tol)
    if status in ("mismatch", "direction_reversed") and alternatives:
        for alt, label in alternatives:
            alt_res = compare(alt, reported, store=store, rel_tol=rel_tol)
            if alt_res.match_status in ("exact_match", "tolerance_match"):
                return _result(receipt, reported, "compatible_under_assumption", comp, delta,
                               note_prefix + notes + f"; reproduced only under the alternative {alt.test_id} ({label}): {alt_res.notes}")
    return _result(receipt, reported, status, comp, delta, note_prefix + notes)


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
                  alternatives: list[tuple[ExecutionReceipt, str]] = (),
                  rel_tol: float = DEFAULT_REL_TOL) -> list[ComparisonResult]:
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
    return results


def vector_summary(values: list[float | None]) -> dict[str, Any]:
    arr = np.array([v for v in values if v is not None], dtype=float)
    return {"n": int(len(arr)), "min": float(arr.min()) if len(arr) else None, "max": float(arr.max()) if len(arr) else None}
