"""A printed percentage the model wrote as a proportion ('75%' as 0.75) used to be dropped as 'not in its printed
text', so the claim lost a value its tests had reproduced. The printed number is restored instead; nothing else is."""

from __future__ import annotations

from reviewer.compiler.validation import printed_percent
from reviewer.execution.receipts import ReportedValue

ANCHOR = "paper:paper.pdf:p2"


def rv(text: str, value: float, unit: str = "proportion") -> ReportedValue:
    return ReportedValue(claim_id=1, text=text, value=value, unit=unit, anchor=ANCHOR)


def test_a_percent_written_as_a_proportion_is_compared_as_printed():
    fixed = printed_percent(rv("75%", 0.75))
    assert (fixed.value, fixed.unit) == (75.0, "percent")
    assert printed_percent(rv("94.4 %", 0.944)).value == 94.4


def test_values_already_printed_or_without_a_percent_sign_are_left_alone():
    for same in (rv("75%", 75.0, "percent"), rv("0.75", 0.75), rv("75% (0.75)", 0.75), rv("75%", 0.7)):
        assert printed_percent(same) is same
