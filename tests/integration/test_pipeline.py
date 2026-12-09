"""Milestone 4 end-to-end tests: ingest -> compile -> execute -> compare -> adjudicate -> link -> collection,
on a small synthetic collection written to disk, with a fake LLM. Covers concurrency, per-paper failure
isolation, the paper filter, the deadline fallback, resume from checkpoints, telemetry and the CLI."""

from __future__ import annotations

import json
import time

import pytest

from reviewer.adjudication.models import CollectionSummary, PaperDossier
from reviewer.cli import main as cli_main
from reviewer.supervisor import DEFAULT_DEADLINE_S, WAVE_DEADLINE_S, RunOptions, deadline_for, run
from tests.m4_helpers import CLEAN_PAGES, RoutedLLM, all_supported, compile_draft, make_trial_paper

pytestmark = pytest.mark.slow
ALPHA, BETA = "trial_alpha", "trial_beta"


@pytest.fixture(scope="module")
def collection(tmp_path_factory):
    root = tmp_path_factory.mktemp("m4_collection")
    make_trial_paper(root / ALPHA, CLEAN_PAGES)
    make_trial_paper(root / BETA, code=True)
    return root


def routes(pid: str, **override):
    draft = compile_draft(pid) if pid == BETA else compile_draft(pid, with_conflicts=False, with_erratum=False)
    base = {"compile*": draft, "repair": {"tests": [], "dropped": []}, "adjudicate*": {}, "link:*:entailment*": all_supported,
            "link:*:repair*": {"assertions": [], "dropped": []}, "collection*": {},
            "recheck*": {"rechecks": [{"test_id": "T005", "outcome": "method_correct", "reason": "pooled control rate"}]}}
    base.update(override.get(pid, {}))
    return base


def factory(clients: dict, **override):
    def make(pid: str, role: str):
        if role != "main":
            return None
        clients[pid] = RoutedLLM(routes(pid, **override))
        return clients[pid]
    return make


def load(out, pid) -> PaperDossier:
    return PaperDossier.model_validate_json((out / "dossiers" / f"{pid}.json").read_text(encoding="utf-8"))


def test_full_run_writes_every_output(collection, tmp_path):
    clients: dict = {}
    res = run(RunOptions(collection, tmp_path, workers=2, llm_factory=factory(clients)))
    rep = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))
    assert rep["dossier_paths"] == {ALPHA: "full", BETA: "full"} and rep["missing_outputs"] == [] and not res.stragglers
    for pid in (ALPHA, BETA):
        assert (tmp_path / "dossiers" / f"{pid}.md").exists()
    alpha, beta = load(tmp_path, ALPHA), load(tmp_path, BETA)
    assert [v.verdict for v in alpha.evidence_check] == ["Verified", "Verified"] and alpha.recommendation.decision == "Accept"
    assert alpha.reporting_gaps.documented_problems == [] and alpha.data_and_code_check.failed == []
    assert [v.verdict for v in beta.evidence_check] == ["Verified", "Verified", "Verified", "Contradicted"]
    assert any("analysis.py" in a.text for a in beta.data_and_code_check.could_not_be_run)
    assert any("already applied" in a.text for a in beta.data_and_code_check.verified)  # resolved erratum
    CollectionSummary.model_validate_json((tmp_path / "collection_summary.json").read_text(encoding="utf-8"))
    assert (tmp_path / "collection_summary.md").exists()
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert all(f'id="{pid}"' in page for pid in (ALPHA, BETA)) and 'id="collection"' in page
    assert page.count('class="badge bad">Contradicted</span>') == 1 and page.count('class="badge ok">Verified</span>') == 5
    assert "Checks behind this verdict" in page and "<mark>" in page
    # telemetry
    assert rep["tokens"]["prompt"] > 0 and rep["llm_usage"]["routed-test"]["calls"] >= 7
    assert {"ingest", "collection"} <= set(rep["stage_seconds"])
    assert {"compile", "execute", "adjudicate", "link"} <= set(rep["papers"][BETA]["stage_seconds"])
    # one blind re-check for BETA's failed test, none for ALPHA (nothing failed); the contradiction stands
    assert clients[BETA].purposes().count("recheck") == 1 and "recheck" not in clients[ALPHA].purposes()
    assert any("follows the paper's described method" in a.text for a in beta.evidence_check[3].assertions)
    assert rep["estimated_usd"] is None or rep["estimated_usd"] >= 0
    # one semantic call per dossier, one for the collection summary
    for pid in (ALPHA, BETA):
        assert [p for p in clients[pid].purposes() if p.endswith("entailment")] == [f"link:{pid}:entailment"]


def test_resume_reuses_compiled_checkpoints(collection, tmp_path):
    run(RunOptions(collection, tmp_path, workers=2, llm_factory=factory({})))
    clients: dict = {}
    res = run(RunOptions(collection, tmp_path, workers=2, resume=True,
                         llm_factory=factory(clients, **{ALPHA: {"compile*": RuntimeError("must not be called")},
                                                         BETA: {"compile*": RuntimeError("must not be called")}})))
    assert res.report["dossier_paths"] == {ALPHA: "full", BETA: "full"}
    assert not any(p.startswith("compile") for c in clients.values() for p in c.purposes())


def test_one_failing_paper_never_sinks_the_collection(collection, tmp_path):
    res = run(RunOptions(collection, tmp_path, workers=2, llm_factory=factory(
        {}, **{ALPHA: {"compile*": RuntimeError("provider exploded")}, BETA: {"adjudicate*": RuntimeError("timeout")}})))
    assert res.report["dossier_paths"] == {ALPHA: "minimal", BETA: "deterministic"}
    assert "provider exploded" in " ".join(res.report["paper_errors"][ALPHA])
    beta = load(tmp_path, BETA)
    assert beta.degraded and [v.verdict for v in beta.evidence_check][3] == "Contradicted"
    assert load(tmp_path, ALPHA).degraded and res.report["missing_outputs"] == []


def test_paper_filter_runs_one_paper(collection, tmp_path):
    res = run(RunOptions(collection, tmp_path, paper_filter=["BETA"], workers=1, llm_factory=factory({})))
    assert res.report["papers_reviewed"] == [BETA] and not (tmp_path / "dossiers" / f"{ALPHA}.json").exists()


def test_the_default_deadline_grows_with_the_collection():
    assert deadline_for(1, 5) == deadline_for(5, 5) == max(DEFAULT_DEADLINE_S, WAVE_DEADLINE_S)
    assert deadline_for(40, 5) == 8 * WAVE_DEADLINE_S  # queued papers still get their turn
    assert deadline_for(0, 0) >= DEFAULT_DEADLINE_S


def test_deadline_gives_fallback_dossiers(collection, tmp_path):
    def slow(system, user):
        time.sleep(4)
        return compile_draft(BETA)

    started = time.perf_counter()
    res = run(RunOptions(collection, tmp_path, workers=2, deadline_s=1.0,
                         llm_factory=factory({}, **{ALPHA: {"compile*": slow}, BETA: {"compile*": slow}})))
    assert res.stragglers and set(res.report["dossier_paths"].values()) == {"minimal"}
    assert any("deadline" in e for e in res.report["errors"]) and res.report["missing_outputs"] == []
    assert time.perf_counter() - started < 60


def test_cli_no_llm(collection, tmp_path, capsys):
    code = cli_main(["--input", str(collection), "--output", str(tmp_path), "--no-llm", "--workers", "2"])
    assert code == 0
    assert "2 dossiers (0 full, 0 deterministic, 2 minimal)" in capsys.readouterr().out
    rep = json.loads((tmp_path / "run_report.json").read_text(encoding="utf-8"))
    assert rep["llm_enabled"] is False and rep["models"] == {"main": None, "vision": None}
    assert cli_main(["--input", str(tmp_path / "nope"), "--output", str(tmp_path)]) == 2
