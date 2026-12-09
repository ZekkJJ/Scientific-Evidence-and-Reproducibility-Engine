"""Checked code: the code round's scripts pass a static allowlist, run in a separate process without keys, never
contain the value they recompute, and can only confirm a printed value, never refute it."""

from __future__ import annotations

import os
import re

import pandas as pd
import pytest

from reviewer.compiler.ir import SIRTestSpec
from reviewer.compiler.methodology import compile_paper
from reviewer.compiler.validation import SpecValidator
from reviewer.execution.checked_code import CodeError, _child_env, _spawn, check_code, run_checked
from reviewer.execution.comparator import CODE_NOTE
from reviewer.execution.receipts import ReportedValue
from reviewer.execution.run import execute_and_compare
from tests.m4_helpers import RoutedLLM
from tests.synthetic_store import P1, P2, PID, TRIAL_ANCHOR, build_store

CONTROL_RATE = 'ctrl = df[df["Arm"] == "Control"]\nresult = 100 * (ctrl["Responder"] == "Yes").mean()\n'


@pytest.fixture()
def store(tmp_path):
    return build_store(tmp_path)


def test_the_allowlist_accepts_plain_analysis_code():
    code = ('per = df.groupby("Site")["Score"].mean()\nfit = np.polyfit(df["Score"], df["Score"] * 2, 1)\n'
            'r = stats.pearsonr(df["Score"], df["Score"])\nresult = float(per.max() - fit[0])\n')
    assert check_code(code) == []


@pytest.mark.parametrize("code, problem", [
    ("import os\nresult = 1", "import"),
    ("result = open('x').read()", "'open'"),
    ("result = df.__class__", "underscore"),
    ("df.to_csv('x.csv')\nresult = 1", "'to_csv'"),
    ("result = pd.read_csv('http://x')", "'read_csv'"),
    ("result = eval('1')", "'eval'"),
    ("result = getattr(df, 'x')", "'getattr'"),
    ("g = (x for x in [1])\nresult = g.gi_frame", "'gi_frame'"),
    ("result = df.query('Score > 1')", "'query'"),
    ("x = 1", "assign the computed number to `result`"),
])
def test_the_allowlist_refuses_imports_files_internals_and_string_evaluation(code, problem):
    assert any(problem in e for e in check_code(code)), check_code(code)


def test_a_script_runs_in_its_own_process_and_returns_one_number():
    frame = pd.DataFrame({"subject": ["a", "a", "b", "c", "c", "c"], "y": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]})
    code = 'per = df.groupby("subject")["y"].count()\nresult = (per >= 2).mean()\n'
    assert run_checked(code, [frame]) == pytest.approx(2 / 3)
    with pytest.raises(CodeError, match="KeyError"):
        run_checked('result = df["missing"].mean()', [frame])
    with pytest.raises(CodeError, match="one number"):
        run_checked('result = df["y"]', [frame])
    with pytest.raises(CodeError, match="stopped"):
        run_checked("x = 0\nwhile True:\n    x += 1\nresult = x", [frame], timeout=3)
    with pytest.raises(CodeError, match="refused"):
        run_checked("import os\nresult = 1", [frame])


def test_the_script_process_gets_no_keys_from_the_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-a-key")
    monkeypatch.setenv("NEURALWATT_API_KEY", "nw-test-not-a-key")
    env = _child_env("C:/tmp" if os.name == "nt" else "/tmp")
    assert not any("KEY" in k or "TOKEN" in k for k in env)


def test_the_run_time_lock_holds_even_when_the_static_check_is_bypassed(tmp_path):
    # each of these slips past nothing in production (check_code refuses them first); here the process lock alone
    # must stop them
    frame = pd.DataFrame({"y": [1.0, 2.0]})
    target = tmp_path / "written.txt"
    for code in (f"np.savetxt({str(target)!r}, np.zeros(2))" + chr(10) + "result = 1",
                 "result = pd.read_csv('pyproject.toml').shape[0]",
                 "import socket" + chr(10) + "result = 1"):
        with pytest.raises(CodeError):
            _spawn(code, [frame], timeout=20)
    assert not target.exists()


def code_spec(code: str, test_id: str = "T201", claim_id: int = 1, inputs=(TRIAL_ANCHOR,)) -> SIRTestSpec:
    return SIRTestSpec(test_id=test_id, claim_id=claim_id, operation="python_code", input_evidence=list(inputs),
                       method_evidence=[P2], parameters={"code": code, "scale": "percent"})


def test_the_validator_rejects_a_script_that_holds_its_target_or_reads_no_table(store):
    v = SpecValidator(store, PID)
    target = ReportedValue(claim_id=1, text="33%", value=33, unit="percent", anchor=P1, test_id="T201")
    assert v.validate(code_spec(CONTROL_RATE), [target]) == []
    assert any("target leakage" in e for e in v.validate(code_spec("result = 33\n"), [target]))
    assert any("must be a supplied table" in e for e in v.validate(code_spec(CONTROL_RATE, inputs=(TRIAL_ANCHOR, P1)), [target]))
    assert any("import" in e for e in v.validate(code_spec("import os\nresult = 1"), [target]))


def _draft(code_value_claim: bool = True) -> dict:
    return {"claims": [
        {"claim_id": 1, "statement": "Half of treated patients responded (median across sites).",
         "quote": "The response rate in the treated arm was 50% (median of the three sites)", "anchor": P1, "testable": True,
         "reported_values": [{"text": "50%", "value": 50, "unit": "percent", "relation": "=", "anchor": P1, "test_id": "T001"}]},
        {"claim_id": 2, "statement": "Controls responded less often.", "quote": "compared with 33% in controls",
         "anchor": P1, "testable": False, "not_testable_reason": "no operator computes this",
         "reported_values": [{"text": "33%", "value": 33, "unit": "percent", "relation": "=", "anchor": P1}]}],
        "tests": [{"test_id": "T001", "claim_id": 1, "operation": "grouped_rate", "input_evidence": [TRIAL_ANCHOR],
                   "method_evidence": [P2], "population": {"filters": [{"column": "Arm", "op": "==", "value": "Treated"}]},
                   "group_by": ["Site"], "aggregation": "median_of_groups",
                   "parameters": {"event": [{"column": "Responder", "op": "==", "value": "Yes"}]}}]}


def _code_reply(code: str):
    def reply(system, user):
        vid = int(re.search(r'"value_id": (\d+),\s*"claim_id": 2', user).group(1))
        return {"tests": [code_spec(code, claim_id=2).model_dump(mode="json")], "bindings": [{"value_id": vid, "test_id": "T201"}]}
    return reply


def test_the_code_round_scripts_a_value_no_operator_could_test_and_the_claim_becomes_testable(store):
    llm = RoutedLLM({"compile*": _draft(), "coverage": {"tests": [], "bindings": []}, "code": _code_reply(CONTROL_RATE)})
    compiled = compile_paper(store, PID, llm)
    assert [t.test_id for t in compiled.tests] == ["T001", "T201"]
    assert {c.claim_id: c.testable for c in compiled.claims} == {1: True, 2: True}
    assert {rv.text: rv.test_id for rv in compiled.reported_values}["33%"] == "T201"
    assert "python_code" not in next(p for p in llm.prompts if p["purpose"] == "compile")["system"]
    execution = execute_and_compare(compiled, store)
    t201 = next(c for c in execution.comparisons if c.test_id == "T201")
    assert t201.match_status in ("exact_match", "tolerance_match")
    assert next(r for r in execution.receipts if r.test_id == "T201").lane == "checked_code"


def test_a_script_that_fails_its_trial_run_gets_one_repair(store):
    broken = 'ctrl = df[df["Group"] == "Control"]\nresult = 100 * (ctrl["Responder"] == "Yes").mean()\n'
    llm = RoutedLLM({"compile*": _draft(), "coverage": {"tests": [], "bindings": []}, "code": _code_reply(broken),
                     "code repair": {"tests": [code_spec(CONTROL_RATE, claim_id=2).model_dump(mode="json")], "dropped": []}})
    compiled = compile_paper(store, PID, llm)
    assert [t.test_id for t in compiled.tests] == ["T001", "T201"]
    repair_prompt = next(p for p in llm.prompts if p["purpose"] == "code repair")["user"]
    assert "Group" in repair_prompt and "Arm: text" in repair_prompt


def test_a_script_can_confirm_a_printed_value_but_never_refute_it(store):
    treated = 'tr = df[df["Arm"] == "Treated"]\nresult = 100 * (tr["Responder"] == "Yes").mean()\n'  # 60, not 33
    llm = RoutedLLM({"compile*": _draft(), "coverage": {"tests": [], "bindings": []}, "code": _code_reply(treated)})
    execution = execute_and_compare(compile_paper(store, PID, llm), store)
    t201 = next(c for c in execution.comparisons if c.test_id == "T201")
    assert t201.match_status == "unassessable" and CODE_NOTE in t201.notes


def test_a_scripts_discrepancy_is_reported_as_an_unconfirmed_problem_not_hidden(store):
    from reviewer.adjudication.facts import FactBook, data_and_code_items, documented_problems
    from reviewer.adjudication.uncertainty import assess_claim

    treated = 'tr = df[df["Arm"] == "Treated"]' + chr(10) + 'result = 100 * (tr["Responder"] == "Yes").mean()' + chr(10)
    llm = RoutedLLM({"compile*": _draft(), "coverage": {"tests": [], "bindings": []}, "code": _code_reply(treated)})
    compiled = compile_paper(store, PID, llm)
    execution = execute_and_compare(compiled, store)
    claim2 = next(c for c in compiled.claims if c.claim_id == 2)
    a = assess_claim(claim2, compiled, execution, [])
    assert [rv.text for rv, _ in a.scripted] == ["33%"] and not a.contradictions and not a.uncompared
    assert a.default == "Cannot be assessed" and "Contradicted" not in a.allowed
    assert any("a script the compiler wrote recomputed 60" in r for r in a.reasons)
    book = FactBook(compiled, execution, [])
    problems = [p.text for p in documented_problems(book, [a])]
    assert any(p.startswith("Unconfirmed discrepancy, claim 2 (found only by a script") and "60" in p and "33%" in p
               for p in problems), problems
    failed = [x.text for x in data_and_code_items(book)["failed"]]
    assert any("script the compiler wrote" in f and "does not count against the claim" in f for f in failed), failed


def test_no_code_round_without_untested_values_or_tables(store):
    d = _draft()
    d["claims"] = d["claims"][:1]
    llm = RoutedLLM({"compile*": d, "coverage": {"tests": [], "bindings": []}})
    compile_paper(store, PID, llm)
    assert "code" not in [p["purpose"] for p in llm.prompts]


def test_a_script_whose_report_names_a_p_value_is_compared_with_a_printed_p_value():
    from types import SimpleNamespace

    from reviewer.execution.comparator import computes_p_value

    def receipt(report):
        return SimpleNamespace(computed_metadata={"operation": "python_code", "report": report})
    assert computes_p_value(receipt("two-sided p-value of a Z test"))
    assert computes_p_value(receipt("P value (chi-square)")) and computes_p_value(receipt(None))
    assert not computes_p_value(receipt("median sensitivity")) and not computes_p_value(receipt("odds ratio"))


def test_a_scripts_p_value_never_verifies_a_printed_p_value_but_a_descriptive_match_still_counts():
    from reviewer.execution.comparator import CODE_P_MATCH, compare_bound
    from reviewer.execution.receipts import ExecutionReceipt

    def receipt(value, report):
        return ExecutionReceipt(run_id="R-x-T201-1", claim_id=1, test_id="T201", status="ok", lane="checked_code",
                                code_hash="0" * 64, duration_ms=1, computed_value=value,
                                computed_metadata={"operation": "python_code", "report": report, "scale": "raw"})
    rv = ReportedValue(claim_id=1, text="P = 0.014", value=0.014, unit="raw", anchor=P1)
    same = compare_bound(receipt(0.0141, "two-sided p-value"), [rv])[0]
    assert same.match_status == "unassessable" and same.notes.startswith(CODE_P_MATCH)
    share = ReportedValue(claim_id=1, text="63%", value=63, unit="percent", anchor=P1)
    assert compare_bound(receipt(62.86, "median share"), [share])[0].match_status in ("exact_match", "tolerance_match")
