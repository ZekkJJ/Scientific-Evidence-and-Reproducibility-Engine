"""Milestone 1 real-data smoke tests. Regression only: these values never enter production logic."""

from __future__ import annotations

import pytest

from tests.conftest import find_paper

pytestmark = pytest.mark.starter


def _cell(rows, ref):
    letters = "".join(ch for ch in ref if ch.isalpha())
    number = int("".join(ch for ch in ref if ch.isdigit()))
    col = 0
    for ch in letters:
        col = col * 26 + (ord(ch) - 64)
    return rows[number - 1][col - 1]


@pytest.fixture(scope="module")
def mathys_ex(starter_root):
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(find_paper(starter_root, "Mathys") / "data/supplementary_table_02.xlsx"))
    return wb.get_sheet_by_name("Ex").to_python(skip_empty_area=False)


@pytest.fixture(scope="module")
def cohen_s6(starter_root):
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(find_paper(starter_root, "Cohen") / "data/supplementary_tables_S1_to_S11.xlsx"))
    return wb.get_sheet_by_name("Table S6").to_python(skip_empty_area=False)


def test_mathys_ex_coordinates(mathys_ex):
    assert _cell(mathys_ex, "Y2") == "late.pathology.mean"
    assert _cell(mathys_ex, "Z2") == "early.pathology.mean"
    assert _cell(mathys_ex, "AA2") == "IndModel.FC"
    assert _cell(mathys_ex, "W3") == "DYNLL1"
    assert _cell(mathys_ex, "Y3") == pytest.approx(1.36970119881168)
    assert _cell(mathys_ex, "Z3") == pytest.approx(0.710661098831913)
    assert _cell(mathys_ex, "AA3") == pytest.approx(0.946627568367757)


def test_cohen_s6_coordinates_and_footnotes(cohen_s6):
    assert _cell(cohen_s6, "E3") == "AFP (pg/ml)"
    assert _cell(cohen_s6, "E5") == "*715.308"
    assert str(_cell(cohen_s6, "A1822")).startswith("*Protein concentration below the limit of detection")
    assert str(_cell(cohen_s6, "A1823")).startswith("**Protein concentration above the limit of detection")
    assert _cell(cohen_s6, "A1824") == "NA: Not available"


def test_skip_empty_area_false_keeps_absolute_rows(starter_root):
    """Mathys 'Summary' sheets start on row 2; skip_empty_area=True would shift every citation by one row."""
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(find_paper(starter_root, "Mathys") / "data/supplementary_table_01.xlsx"))
    sheet = wb.get_sheet_by_name("Summary")
    absolute = sheet.to_python(skip_empty_area=False)
    trimmed = sheet.to_python(skip_empty_area=True)
    assert all(v in ("", None) for v in absolute[0])
    assert absolute[1] == trimmed[0]


def test_legacy_xls_reads(starter_root):
    from python_calamine import CalamineWorkbook

    wb = CalamineWorkbook.from_path(str(find_paper(starter_root, "Mathys") / "data/supplementary_table_08.xls"))
    assert wb.sheet_names == ["Summary", "S8"]


@pytest.mark.slow
def test_rdata_objects(starter_root):
    import rdata

    objects = rdata.read_rda(find_paper(starter_root, "Parsons") / "data/ParsonsGBM08.rda")
    shapes = {name: obj.shape for name, obj in objects.items()}
    assert shapes == {
        "BackRatesGBM": (3, 25),
        "GeneAlterGBM": (875, 7),
        "GeneCovGBM": (372078, 5),
        "GeneSampGBM": (41342, 3),
    }
    assert list(objects["GeneAlterGBM"].columns) == ["Gene", "Type", "Sample", "Screen", "WTNuc", "Context", "MutNuc"]
