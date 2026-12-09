"""Row labels reach the model cut at a fixed length. A selector built from a cut label must still find its row when
the cut text names exactly one row, and must select nothing when it could name several."""

from __future__ import annotations

import pandas as pd

from reviewer.compiler.context import SAMPLE_CHARS, _fmt_sample
from reviewer.execution.tables import row_mask

LABELS = pd.Series(["Sex", "Sex and self-reported family history of the disease", "Sex plus all clinical risk factors",
                    "Clinical"])


def test_an_exact_label_wins_and_spacing_or_case_do_not_matter():
    assert row_mask(LABELS, "  sex ").tolist() == [True, False, False, False]


def test_a_cut_label_finds_the_one_row_it_starts():
    cut = LABELS[1][:SAMPLE_CHARS]
    assert row_mask(LABELS, cut).tolist() == [False, True, False, False]
    assert row_mask(LABELS, cut + "...").tolist() == [False, True, False, False]


def test_a_prefix_shared_by_several_rows_or_too_short_selects_nothing():
    assert not row_mask(LABELS, "Sex an").any()  # too short to name a row
    assert not row_mask(pd.Series(["Model A with sex", "Model A with age"]), "Model A with").any()
    assert not row_mask(LABELS, "Clin").any()


def test_the_manifest_marks_a_cut_label():
    text = _fmt_sample([LABELS[1], "short", 0.123456789])
    assert text.startswith(LABELS[1][:SAMPLE_CHARS].rstrip() + "...")
    assert "short" in text and "0.123457" in text
