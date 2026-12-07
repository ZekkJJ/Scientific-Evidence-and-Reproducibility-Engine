"""Synthetic non-biomedical paper folders (economics, machine learning, physics) in the hackathon layout.

Everything is generated here into a temporary folder; no competition data is used. Known truths:
- economics: log_wage = 2.000 + 0.123 * treated + d with group-wise zero-sum d, so the OLS training
  coefficient is exactly 0.123 (classical SE 0.016); the paper prints '0.123***' and '(0.016)'.
- machine learning: transformer accuracies 0.872, 0.874, 0.876 -> mean 0.874; F1 mean 0.861.
- physics: temperatures 21.4, 21.5, 21.5, 21.6, 21.5 -> mean 21.5.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

from tests.synthetic import make_text_pdf

ECON, ML, PHYS = "labour_training_study", "text_classifier_study", "cantilever_study"

# ---------------------------------------------------------------- economics

ECON_P1 = "\n".join([
    "Job training and wages: evidence from a small programme",
    "Abstract. We study whether a short job-training programme raised hourly wages.",
    "Results. Completing the training raised log hourly wages by 0.123 log points",
    "(Table 2, column 1), an effect significant at the 1% level.",
])
ECON_P2 = "\n".join([
    "Table 2. Effect of training on log hourly wages",
    "(1) (2)",
    "Training 0.123*** 0.118**",
    "(0.016) (0.047)",
    "Years of schooling 0.052*",
    "(0.029)",
    "Observations 12 12",
    "Standard errors in parentheses. * p<0.10, ** p<0.05, *** p<0.01",
    "Methods. We regress log hourly wages on a training indicator by ordinary least squares.",
])
ECON_DO = """* Effect of training on log hourly wages
use "data/wages.dta", clear
regress log_wage treated
regress log_wage treated educ, robust
esttab using "data/regression_table.tsv", se star(* 0.10 ** 0.05 *** 0.01)
"""
REGRESSION_TSV = (
    "\t(1)\t(2)\n"
    "Training\t0.123***\t0.118**\n"
    "\t(0.016)\t(0.047)\n"
    "Years of schooling\t\t0.052*\n"
    "\t\t(0.029)\n"
    "Observations\t12\t12\n"
    "Standard errors in parentheses. * p<0.10, ** p<0.05, *** p<0.01\n"
)
_D = [-0.04, -0.02, 0.0, 0.0, 0.02, 0.04]


def wages_frame():
    import pandas as pd

    rows = []
    for i, d in enumerate(_D):
        rows.append({"worker_id": i + 1, "treated": 0, "educ": 10 + i, "log_wage": round(2.000 + d, 3)})
    for i, d in enumerate(_D):
        rows.append({"worker_id": i + 7, "treated": 1, "educ": 11 + i, "log_wage": round(2.123 + d, 3)})
    return pd.DataFrame(rows)


def make_econ_paper(folder: Path) -> Path:
    make_text_pdf(folder / "paper.pdf", [ECON_P1, ECON_P2])
    (folder / "README.md").write_text("# Training and wages\n\nPaper, worker-level data (Stata) and the do-file.\n", encoding="utf-8")
    (folder / "data").mkdir(parents=True, exist_ok=True)
    wages_frame().to_stata(folder / "data" / "wages.dta", write_index=False)
    (folder / "data" / "regression_table.tsv").write_text(REGRESSION_TSV, encoding="utf-8")
    (folder / "code").mkdir(parents=True, exist_ok=True)
    (folder / "code" / "analysis.do").write_text(ECON_DO, encoding="utf-8")
    make_text_pdf(folder / "supplements" / "appendix.pdf", ["Appendix. The programme ran for six weeks."])
    return folder


# ---------------------------------------------------------------- machine learning

ML_P1 = "\n".join([
    "Text classification with a small transformer",
    "Abstract. We compare a transformer with a logistic-regression baseline.",
    "Results. Averaged over three seeds, the transformer reached a test accuracy of 0.874,",
    "against 0.812 for logistic regression (Table 1).",
    "Table 1. Mean test accuracy and macro F1 over three seeds",
    "Model Accuracy F1",
    "Logistic regression 0.812 0.790",
    "Transformer 0.874 0.861",
    "Methods. Accuracy is averaged over the seeds of each model.",
])
RESULTS = [
    {"model": "logistic_regression", "seed": 1, "accuracy": 0.810, "f1": 0.788},
    {"model": "logistic_regression", "seed": 2, "accuracy": 0.812, "f1": 0.790},
    {"model": "logistic_regression", "seed": 3, "accuracy": 0.814, "f1": 0.792},
    {"model": "transformer", "seed": 1, "accuracy": 0.872, "f1": 0.860},
    {"model": "transformer", "seed": 2, "accuracy": 0.874, "f1": 0.861},
    {"model": "transformer", "seed": 3, "accuracy": 0.876, "f1": 0.862},
]
TRAIN_PY = """import json
from pathlib import Path


def main():
    results = json.loads(Path("data/results.json").read_text())
    print(len(results))


if __name__ == "__main__":
    main()
"""
NOTEBOOK: dict[str, Any] = {
    "cells": [
        {"cell_type": "markdown", "metadata": {}, "source": ["# Training the classifier\n", "Seeds 1 to 3."]},
        {"cell_type": "code", "execution_count": 1, "metadata": {}, "outputs": [],
         "source": ["import json\n", "from pathlib import Path\n", "\n", "results = json.loads(Path('data/results.json').read_text())"]},
        {"cell_type": "code", "execution_count": 2, "metadata": {},
         "outputs": [{"name": "stdout", "output_type": "stream", "text": ["0.874\n"]}],
         "source": ["acc = [r['accuracy'] for r in results if r['model'] == 'transformer']\n", "print(sum(acc) / len(acc))"]},
        {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": []},
        {"cell_type": "markdown", "metadata": {}, "source": ["Done."]},
    ],
    "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
    "nbformat": 4, "nbformat_minor": 5,
}


def make_ml_paper(folder: Path) -> Path:
    make_text_pdf(folder / "paper.pdf", [ML_P1])
    (folder / "README.md").write_text("# Text classifier\n\nResults per seed are in data/results.json.\n", encoding="utf-8")
    (folder / "data").mkdir(parents=True, exist_ok=True)
    (folder / "data" / "results.json").write_text(json.dumps(RESULTS, indent=2) + "\n", encoding="utf-8")
    (folder / "data" / "config.json").write_text(json.dumps({"lr": 0.001, "epochs": 3, "layers": [64, 64]}, indent=2), encoding="utf-8")
    (folder / "code").mkdir(parents=True, exist_ok=True)
    (folder / "code" / "train.py").write_text(TRAIN_PY, encoding="utf-8")
    (folder / "notebook.ipynb").write_text(json.dumps(NOTEBOOK, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return folder


# ---------------------------------------------------------------- physics / engineering

PHYS_P1 = "\n".join([
    "Deflection of a steel cantilever under static load",
    "Abstract. We measure the tip deflection of a cantilever at five load steps.",
    "Results. Deflection grew linearly with load (Table 1).",
    "The mean laboratory temperature during the measurements was 21.5 C.",
    "Table 1. Tip deflection by load",
    "Load (N) Deflection (mm)",
    "0.0 0.00",
    "2.0 1.21",
    "4.0 2.39",
    "Methods. Temperatures were logged at every load step and averaged.",
])
MEASUREMENTS_TXT = """load_N   deflection_mm   temperature_C
0.0      0.00            21.4
2.0      1.21            21.5
4.0      2.39            21.5
6.0      3.62            21.6
8.0      4.80            21.5
"""
CALIBRATION_DAT = """# Strain-gauge calibration, bench 2
# strain_ue  voltage_mV
0     0.000
100   0.512
200   1.025
300   1.537
"""
README_TXT = """Cantilever deflection study
===========================
This folder holds the paper, the raw measurements and the processing scripts.
Measurements were taken at 2 N load steps; see data/measurements.txt.
"""
PROCESS_PY = """import numpy as np

data = np.loadtxt("measurements.txt", skiprows=1)
print(data[:, 2].mean())
"""
PLOT_M = """% Plot deflection against load
d = load('measurements.txt');
plot(d(:,1), d(:,2), 'o-');
"""
RUN_ALL_SH = "#!/bin/sh\npython data/process.py\n"


def pyarrow_installed() -> bool:
    return importlib.util.find_spec("pyarrow") is not None


def make_physics_paper(folder: Path) -> Path:
    make_text_pdf(folder / "paper.pdf", [PHYS_P1])
    (folder / "README.txt").write_text(README_TXT, encoding="utf-8")
    data = folder / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "measurements.txt").write_text(MEASUREMENTS_TXT, encoding="utf-8")
    (data / "calibration.dat").write_text(CALIBRATION_DAT, encoding="utf-8")
    if pyarrow_installed():  # a real file where it can be read; otherwise only its bytes matter
        import pandas as pd

        pd.DataFrame({"x": [1.0, 2.0], "y": [0.1, 0.2]}).to_parquet(data / "raw_scans.parquet")
    else:
        (data / "raw_scans.parquet").write_bytes(b"PAR1" + b"\x00" * 64 + b"PAR1")
    (data / "scan_cache.pkl").write_bytes(b"\x80\x04\x95\x00\x00\x00\x00\x00\x00\x00\x00.")  # never unpickled
    (data / "process.py").write_text(PROCESS_PY, encoding="utf-8")
    (folder / "supplements").mkdir(parents=True, exist_ok=True)
    (folder / "supplements" / "plot_results.m").write_text(PLOT_M, encoding="utf-8")
    (folder / "run_all.sh").write_text(RUN_ALL_SH, encoding="utf-8")
    return folder


def make_nonbio_collection(root: Path) -> Path:
    make_econ_paper(root / ECON)
    make_ml_paper(root / ML)
    make_physics_paper(root / PHYS)
    return root


# ---------------------------------------------------------------- fake-LLM compile drafts


def _page(pid: str, n: int = 1) -> str:
    return f"{pid}:paper.pdf:p{n}"


def nonbio_draft(pid: str) -> dict[str, Any]:
    """The compile reply a model would give for each synthetic paper: one claim, one blind test on the new format."""
    if pid == ECON:
        claim = {"claim_id": 1, "statement": "Training raised log hourly wages by 0.123 log points.",
                 "quote": "Completing the training raised log hourly wages by 0.123 log points", "anchor": _page(pid), "testable": True,
                 "reported_values": [{"text": "0.123***", "value": 0.123, "unit": "raw", "relation": "=", "anchor": _page(pid, 2),
                                      "test_id": "T001"}]}
        test = {"test_id": "T001", "claim_id": 1, "operation": "linear_regression", "input_evidence": [f"{pid}:data/wages.dta:wages"],
                "method_evidence": [_page(pid, 2)], "qualifier_policy": "exclude_qualified",
                "parameters": {"outcome": "log_wage", "predictor": "treated", "report": "coefficient"},
                "description": "OLS coefficient of the training indicator in a regression of log wages"}
        title = "Job training and wages"
    elif pid == ML:
        claim = {"claim_id": 1, "statement": "The transformer reached a mean test accuracy of 0.874.",
                 "quote": "the transformer reached a test accuracy of 0.874", "anchor": _page(pid), "testable": True,
                 "reported_values": [{"text": "0.874", "value": 0.874, "unit": "raw", "relation": "=", "anchor": _page(pid),
                                      "test_id": "T001"}]}
        test = {"test_id": "T001", "claim_id": 1, "operation": "grouped_aggregate", "input_evidence": [f"{pid}:data/results.json"],
                "method_evidence": [_page(pid)], "qualifier_policy": "exclude_qualified",
                "population": {"filters": [{"column": "model", "op": "==", "value": "transformer"}]},
                "parameters": {"column": "accuracy", "statistic": "mean"},
                "description": "mean test accuracy of the transformer over its seeds"}
        title = "Text classification with a small transformer"
    elif pid == PHYS:
        claim = {"claim_id": 1, "statement": "The mean laboratory temperature was 21.5 C.",
                 "quote": "The mean laboratory temperature during the measurements was 21.5 C.", "anchor": _page(pid), "testable": True,
                 "reported_values": [{"text": "21.5", "value": 21.5, "unit": "raw", "relation": "=", "anchor": _page(pid),
                                      "test_id": "T001"}]}
        test = {"test_id": "T001", "claim_id": 1, "operation": "grouped_aggregate", "input_evidence": [f"{pid}:data/measurements.txt"],
                "method_evidence": [_page(pid)], "qualifier_policy": "exclude_qualified",
                "parameters": {"column": "temperature_C", "statistic": "mean"},
                "description": "mean of the logged temperatures over all load steps"}
        title = "Deflection of a steel cantilever"
    else:
        raise KeyError(pid)
    return {"title": title, "claims": [claim], "tests": [test], "errata": [], "concerns": []}
