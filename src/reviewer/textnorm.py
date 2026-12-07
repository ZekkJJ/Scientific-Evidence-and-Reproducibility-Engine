"""Text normalization and number grounding shared by the validator, comparator and linker.

PDF text arrives with ligatures, soft hyphens, U+FFFE hyphenation marks, Unicode minus signs
and OCR noise. Both sides of every quote check are normalized the same way before matching.
"""

from __future__ import annotations

import difflib
import math
import re
import unicodedata
from dataclasses import dataclass

_DASHES = dict.fromkeys(map(ord, "−–—‐‑‒﹣－"), "-")
_DROP = dict.fromkeys(map(ord, "­￾﻿​‌‍"), None)
_TIMES = re.compile(r"\s*[×xX\*·]\s*10\s*\^?\s*")


def normalize(text: str) -> str:
    """NFKC, one dash, no soft hyphens, joined line-break hyphenation, single spaces."""
    s = unicodedata.normalize("NFKC", text or "").translate(_DROP).translate(_DASHES)
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)
    return re.sub(r"\s+", " ", s).strip()


def compact(text: str) -> str:
    """Lowercase alphanumerics plus a few numeric symbols, for whitespace-insensitive matching."""
    s = normalize(text).casefold()
    s = _TIMES.sub("x10^", s)
    return re.sub(r"[^0-9a-z.%x^<>=+\-±]", "", s)


def contains(haystack: str, needle: str, *, fuzzy: bool = False, threshold: float = 0.85) -> bool:
    """True if `needle` occurs in `haystack` after normalization (fuzzy for OCR text)."""
    if not needle or not needle.strip():
        return False
    if normalize(needle).casefold() in normalize(haystack).casefold():
        return True
    h, n = compact(haystack), compact(needle)
    if n and n in h:
        return True
    if not fuzzy or len(n) < 12:
        return False
    return fuzzy_ratio(h, n) >= threshold


def fuzzy_ratio(h: str, n: str) -> float:
    """Best similarity of `n` against any window of `h` of the same length (cheap seed-and-check)."""
    if not h or not n:
        return 0.0
    best = 0.0
    width = len(n)
    seeds = {0}
    for k in range(0, max(1, width - 8), max(1, width // 6)):
        piece = n[k:k + 8]
        start = h.find(piece)
        while start != -1 and len(seeds) < 200:
            seeds.add(max(0, start - k))
            start = h.find(piece, start + 1)
    for s in seeds:
        window = h[s:s + width + width // 10]
        best = max(best, difflib.SequenceMatcher(None, window, n, autojunk=False).ratio())
        if best >= 0.99:
            break
    return best


# ---------------------------------------------------------------- printed numbers

_SCI = re.compile(r"(?<![\w.])(?P<m>[-+]?\d+(?:\.\d+)?)\s*(?:[×xX\*·]\s*10\s*\^?\s*(?P<e>[-+]?\d+)|[eE](?P<e2>[-+]?\d+))(?![\w.])")
MAX_EXPONENT = 300
_POW = re.compile(r"(?<![\d.])10\s*\^?\s*(?P<e>[-+]\d+)")
_PLAIN = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?(?![\w])")


def _decimals(token: str) -> int:
    return len(token.split(".", 1)[1]) if "." in token else 0


def printed_numbers(text: str) -> list[tuple[float, float]]:
    """Every number printed in `text` as (value, half of its last printed digit)."""
    s = normalize(text)
    out: list[tuple[float, float]] = []
    taken: list[tuple[int, int]] = []
    for m in _SCI.finditer(s):
        exp = int(m.group("e") if m.group("e") is not None else m.group("e2"))
        mant = m.group("m")
        if abs(exp) > MAX_EXPONENT:  # an ID or hash fragment, not a number
            taken.append(m.span())
            continue
        out.append((float(mant) * 10.0 ** exp, 0.5 * 10.0 ** (exp - _decimals(mant))))
        taken.append(m.span())
    for m in _POW.finditer(s):
        if any(a <= m.start() < b for a, b in taken):
            continue
        exp = int(m.group("e"))
        if abs(exp) > MAX_EXPONENT:
            continue
        out.append((10.0 ** exp, 0.5 * 10.0 ** exp))
        taken.append(m.span())
    for m in _PLAIN.finditer(s):
        tok = m.group(0)
        if not any(ch.isdigit() for ch in tok) or any(a <= m.start() < b for a, b in taken):
            continue
        clean = tok.replace(",", "")
        try:
            out.append((float(clean), 0.5 * 10.0 ** (-_decimals(clean))))
        except ValueError:
            continue
    return out


def half_unit(text: str, value: float) -> float | None:
    """Half the last printed digit of the number in `text` that equals `value`, or None if absent."""
    for v, h in printed_numbers(text):
        if math.isclose(abs(v), abs(value), rel_tol=1e-9, abs_tol=1e-300) or abs(abs(v) - abs(value)) <= h * 1e-6:
            return h
    return None


def number_printed_in(value: float, haystack: str, text: str | None = None) -> bool:
    """True if `value` (or its printed form `text`) appears in `haystack`."""
    if text and contains(haystack, text):
        return True
    for v, h in printed_numbers(haystack):
        if math.isclose(v, value, rel_tol=1e-9) or (h and abs(v - value) <= h * 1e-6):
            return True
    return False


# ---------------------------------------------------------------- blinding

MASK = "[masked]"
_TOKEN = re.compile(_SCI.pattern + r"|(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?(?![\w])")


def _hides(token_value: float, token_decimals: int, target: float, target_decimals: int) -> bool:
    """True if a printed token shows the target: the same number, or a more precise print that rounds to it."""
    x, t = abs(token_value), abs(target)
    if math.isclose(x, t, rel_tol=1e-9, abs_tol=1e-12):
        return True
    return token_decimals > target_decimals and abs(x - t) <= 0.5 * 10.0 ** (-target_decimals) + 1e-12


def mask_numbers(text: str, targets: list[tuple[float, int]], *, mask: str = MASK) -> str:
    """Replace every printed number that would reveal one of `targets` (value, printed decimals) with `mask`.

    Used to keep a re-check blind to the value a test must recompute. The text is normalized first. Bare
    0 and 1 are never masked (they are everywhere and reveal nothing); callers mask the printed form instead.
    """
    s = normalize(text)
    if not targets or not s:
        return s

    def repl(m: re.Match) -> str:
        tok = m.group(0)
        if not any(ch.isdigit() for ch in tok):
            return tok
        if m.group("m") is not None:
            exp = int(m.group("e") if m.group("e") is not None else m.group("e2"))
            if abs(exp) > MAX_EXPONENT:
                return tok
            value, decimals = float(m.group("m")) * 10.0 ** exp, _decimals(m.group("m")) - exp
        else:
            clean = tok.replace(",", "")
            try:
                value, decimals = float(clean), _decimals(clean)
            except ValueError:
                return tok
            if abs(value) in (0.0, 1.0) and decimals == 0:
                return tok
        return mask if any(_hides(value, decimals, t, d) for t, d in targets) else tok

    return _TOKEN.sub(repl, s)


def blind_targets(text: str, value: float, unit: str) -> list[tuple[float, int]]:
    """The forms a printed value can take elsewhere: as printed, and as a proportion/percent of itself."""
    h = half_unit(text, value)
    decimals = max(0, round(-math.log10(2 * h))) if h else 0
    out = [(value, decimals)]
    if unit == "percent":
        out.append((value / 100.0, decimals + 2))
    elif unit == "proportion":
        out.append((value * 100.0, max(0, decimals - 2)))
    return out


# ---------------------------------------------------------------- regression-table numbers
# Added helpers: they leave printed_numbers / mask_numbers / blind_targets untouched.

_TRAILING_MARK = re.compile(r"\s*(\*{1,4}|†{1,2}|‡)$")
_LEADING_REL = re.compile(r"(<=|>=|≤|≥|<|>)\s*")
_PLAIN_FULL = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?")
_DECORATED_TOKEN = re.compile(
    r"(?<![\w.])(?P<open>[(\[])?(?:(?P<rel><=|>=|≤|≥|<|>)\s*)?"
    r"(?P<num>[-+]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+))"
    r"(?:\s*(?:[×xX·]\s*10\s*\^?\s*(?P<e>[-+]?\d+)|\*\s*10\s*\^\s*(?P<e3>[-+]?\d+))|[eE](?P<e2>[-+]?\d+))?"
    r"(?P<pct>%)?(?P<close>[)\]])?(?P<stars>\*{1,4}|†{1,2}|‡)?(?![\w.])"
)
_RELATIONS = {"≤": "<=", "≥": ">="}


@dataclass(frozen=True)
class DecoratedNumber:
    """A printed number with the decorations a regression table puts around it.

    '0.123***' -> value 0.123 with stars '***' (significance marks); '(0.045)' and '[0.03]' -> the value with
    bracket '()' / '[]' (a standard error, t statistic or interval bound under a coefficient; the sign
    printed inside the brackets is kept as printed). `half` is half of the last printed digit.
    """

    value: float
    half: float
    text: str
    stars: str = ""
    bracket: str = ""
    percent: bool = False
    relation: str = "="

    @property
    def annotation(self) -> str:
        """The decoration as one short tag, e.g. '***', '()' or '()**' ('' for a bare number)."""
        return self.bracket + self.stars


def _core_value(core: str) -> tuple[float, float] | None:
    """(value, half) of an undecorated printed number: plain, e-notation or 'x 10^n' (via _SCI)."""
    if _PLAIN_FULL.fullmatch(core) and any(ch.isdigit() for ch in core):
        clean = core.replace(",", "")
        return float(clean), 0.5 * 10.0 ** (-_decimals(clean))
    m = _SCI.fullmatch(core)
    if m:
        exp = int(m.group("e") if m.group("e") is not None else m.group("e2"))
        if abs(exp) > MAX_EXPONENT:
            return None
        return float(m.group("m")) * 10.0 ** exp, 0.5 * 10.0 ** (exp - _decimals(m.group("m")))
    return None


def parse_reported_number(text: str) -> DecoratedNumber | None:
    """Read one printed number with its regression-table decorations, or None if `text` is not one number.

    Accepts significance stars or daggers after the number (also after closing brackets), one pair of round
    or square brackets, a leading bound (<, <=, >, >=), a percent sign, thousands separators, e-notation and
    'x 10^n' forms: '0.123***', '-1.2**', '(0.045)', '[0.03]', '(0.21)**', '<0.001', '12.5%'.
    """
    printed = normalize(text)
    s = printed
    if not s:
        return None
    stars, bracket, relation = "", "", "="
    m = _TRAILING_MARK.search(s)
    if m:
        stars, s = m.group(1), s[:m.start()]
    if len(s) >= 2 and (s[0], s[-1]) in (("(", ")"), ("[", "]")):
        bracket, s = s[0] + s[-1], s[1:-1].strip()
        m = _TRAILING_MARK.search(s)
        if m:
            if stars:
                return None  # marks both inside and outside the brackets
            stars, s = m.group(1), s[:m.start()]
    m = _LEADING_REL.match(s)
    if m:
        relation, s = _RELATIONS.get(m.group(1), m.group(1)), s[m.end():]
    percent = s.endswith("%")
    if percent:
        s = s[:-1].rstrip()
    core = _core_value(s.strip())
    if core is None:
        return None
    return DecoratedNumber(core[0], core[1], printed, stars, bracket, percent, relation)


def decorated_numbers(text: str) -> list[DecoratedNumber]:
    """Every number printed in `text`, with stars and brackets kept, e.g. a regression-table row.

    Unlike `printed_numbers`, a star directly after a number is a significance mark, never a multiplication
    sign ('0.052* 1045' is 0.052 with one star, then 1045); '*' multiplies only in an explicit '* 10^n'.
    """
    s = normalize(text)
    out: list[DecoratedNumber] = []
    for m in _DECORATED_TOKEN.finditer(s):
        num = m.group("num")
        exp_s = m.group("e") or m.group("e2") or m.group("e3")
        if exp_s is not None:
            exp = int(exp_s)
            if abs(exp) > MAX_EXPONENT:
                continue
            value, half = float(num.replace(",", "")) * 10.0 ** exp, 0.5 * 10.0 ** (exp - _decimals(num))
        else:
            clean = num.replace(",", "")
            value, half = float(clean), 0.5 * 10.0 ** (-_decimals(clean))
        pair = (m.group("open") or "") + (m.group("close") or "")
        out.append(DecoratedNumber(value, half, m.group(0), m.group("stars") or "", pair if pair in ("()", "[]") else "",
                                   bool(m.group("pct")), _RELATIONS.get(m.group("rel") or "=", m.group("rel") or "=")))
    return out
