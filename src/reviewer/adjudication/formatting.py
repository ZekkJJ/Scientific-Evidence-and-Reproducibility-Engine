"""Number formatting for dossier text. Short, and always within print rounding of the receipt value."""

from __future__ import annotations

import math
from typing import Any


def fmt_number(x: float) -> str:
    if x == 0 or not math.isfinite(x):
        return str(x if math.isfinite(x) else "not finite")
    if abs(x) >= 1e6 or abs(x) < 1e-3:
        return f"{x:.3g}"
    if float(x).is_integer():
        return str(int(x))
    return f"{x:.4g}"


def fmt_value(value: Any, scale: str = "raw") -> str:
    if isinstance(value, bool) or value is None:
        return str(value)
    if isinstance(value, (int, float)):
        s = fmt_number(float(value))
        if scale == "proportion" and 0 <= value <= 1:
            s += f" ({fmt_number(float(value) * 100)}%)"
        return s
    if isinstance(value, dict) and "n_rows_compared" in value:
        return f"{value.get('n_match')} of {value.get('n_rows_compared')} rows agreeing"
    if isinstance(value, dict) and "row_numbers" in value:
        return f"a column of {len(value.get('values', []))} values"
    if isinstance(value, dict):
        items = list(value.items())[:6]
        return "; ".join(f"{k}: {fmt_value(v, scale)}" for k, v in items) + ("; ..." if len(value) > 6 else "")
    return str(value)[:80]
