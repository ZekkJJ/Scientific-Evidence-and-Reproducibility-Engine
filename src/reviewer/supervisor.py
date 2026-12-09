"""Collection supervisor: ingest, review papers concurrently, guarantee one dossier per paper, summarize.

Each paper runs in its own worker with its own LLM client and checkpoints. A paper that raises, or is
still running at the collection deadline, gets a fallback dossier built in the main thread from its
checkpoints (deterministic if claims were compiled, otherwise minimal). Missing dossiers score zero,
so the last step re-checks that every discovered paper has valid JSON and Markdown output.
"""

from __future__ import annotations

import json
import os
import shutil
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from reviewer.adjudication.models import PaperDossier
from reviewer.adjudication.verdicts import minimal_dossier
from reviewer.evidence.store import EvidenceStore
from reviewer.ingestion.ingest import ingest_collection
from reviewer.llm import LLMConfig, load_dotenv, make_client, records_as_dicts
from reviewer.pipeline import LLMFactory, PaperOutcome, _write_json, fallback_outcome, now, review_paper, summarize_collection
from reviewer.linker.citations import LinkContext
from reviewer.renderer import render_collection, render_dossier
from reviewer.report_html import REPORT_NAME, write_report
from reviewer.sources import cited_sources, firewall_sentence
from reviewer.telemetry import Telemetry

ARTIFACTS = "_artifacts"
DEFAULT_WORKERS = 5
DEFAULT_DEADLINE_S = 2400  # the least a run gets
WAVE_DEADLINE_S = 1200  # per wave of `workers` papers, so a large collection's queued papers are still reviewed


@dataclass
class RunOptions:
    input_dir: Path
    output_dir: Path
    paper_filter: list[str] | None = None
    workers: int = DEFAULT_WORKERS
    resume: bool = False
    use_llm: bool = True
    deadline_s: float | None = None  # None: scaled to the collection (see deadline_for)
    llm_factory: LLMFactory | None = None


@dataclass
class RunResult:
    report: dict[str, Any]
    outcomes: dict[str, PaperOutcome] = field(default_factory=dict)
    stragglers: bool = False


def deadline_for(n_papers: int, workers: int) -> float:
    """Default run deadline: WAVE_DEADLINE_S per wave of papers, never less than DEFAULT_DEADLINE_S."""
    waves = -(-max(1, n_papers) // max(1, workers))
    return float(max(DEFAULT_DEADLINE_S, WAVE_DEADLINE_S * waves))


def default_factory(use_llm: bool) -> LLMFactory:
    def factory(pid: str, role: str):
        if not use_llm:
            return None
        return make_client(role)
    return factory


def _configs(use_llm: bool) -> dict[str, LLMConfig | None]:
    load_dotenv()
    if not use_llm:
        return {"main": None, "vision": None}
    return {"main": LLMConfig.from_env("main"), "vision": LLMConfig.from_env("vision")}


def _reader_aids(doc, store: EvidenceStore | None, paper_ids: list[str], executions: list, firewall: dict | None):
    """The citation-check sentence and the sources table for a Markdown view; empty if anything goes wrong."""
    if store is None:
        return "", None
    try:
        ctx = LinkContext.for_papers(store, paper_ids, executions)
        return firewall_sentence(firewall), cited_sources(doc, ctx)
    except Exception:
        return "", None


def write_dossier(out: Path, d: PaperDossier, store: EvidenceStore | None = None,
                  outcome: PaperOutcome | None = None) -> None:
    _write_json(out / "dossiers" / f"{d.paper_id}.json", d.model_dump(mode="json"))
    note, rows = _reader_aids(d, store, [d.paper_id], [outcome.execution] if outcome else [],
                              outcome.firewall if outcome else None)
    (out / "dossiers" / f"{d.paper_id}.md").write_text(render_dossier(d, note, rows), encoding="utf-8")


def run(opts: RunOptions) -> RunResult:
    tel = Telemetry()
    out = Path(opts.output_dir)
    artifacts = out / ARTIFACTS
    configs = _configs(opts.use_llm)
    factory = opts.llm_factory or default_factory(opts.use_llm)
    errors: list[str] = []

    # Pass 1: ingest (or reuse the evidence index when resuming)
    with tel.stage("ingest"):
        store = None
        if opts.resume and (artifacts / "evidence").is_dir():
            try:
                store = EvidenceStore.load(artifacts)
                if opts.paper_filter:
                    keep = {p for p in store.indexes if any(f.casefold() in p.casefold() for f in opts.paper_filter)}
                    store = EvidenceStore({p: i for p, i in store.indexes.items() if p in keep or p == "_collection"}, store.cache)
            except Exception as exc:
                errors.append(f"resume: evidence index unreadable ({exc}); re-ingesting")
                store = None
        if store is None:
            ingest = ingest_collection(opts.input_dir, artifacts, only=opts.paper_filter)
            store = ingest.store
    pids = sorted(p for p in store.indexes if p != "_collection")
    if not pids:
        raise SystemExit(f"no papers found in {opts.input_dir}" + (f" matching {opts.paper_filter}" if opts.paper_filter else ""))

    # Passes 2-6: papers in parallel
    deadline_s = opts.deadline_s if opts.deadline_s is not None else deadline_for(len(pids), opts.workers)
    outcomes: dict[str, PaperOutcome] = {}
    started = now()
    pool = ThreadPoolExecutor(max_workers=max(1, opts.workers), thread_name_prefix="paper")
    futures: dict[Future, str] = {pool.submit(review_paper, pid, store, artifacts, factory, tel, opts.resume): pid for pid in pids}
    pending = set(futures)
    while pending:
        remaining = deadline_s - (now() - started)
        if remaining <= 0:
            break
        done, pending = wait(pending, timeout=remaining, return_when=FIRST_COMPLETED)
        for f in done:
            pid = futures[f]
            try:
                outcomes[pid] = f.result()
            except Exception as exc:  # review_paper catches everything; this is the last line of defence
                outcomes[pid] = fallback_outcome(pid, store, artifacts, [f"worker: {type(exc).__name__}: {exc}"], [])
    stragglers = bool(pending)
    for f in pending:
        pid = futures[f]
        errors.append(f"{pid}: still running at the {deadline_s:.0f}s deadline; fallback dossier used")
        outcomes[pid] = fallback_outcome(pid, store, artifacts, ["deadline: paper did not finish in time"], [])
    pool.shutdown(wait=False, cancel_futures=True)

    # every paper gets a dossier, whatever happened
    for pid in pids:
        if pid not in outcomes:
            outcomes[pid] = PaperOutcome(pid, minimal_dossier(store, pid, "not reviewed"), "minimal", ["not reviewed"])
        try:
            write_dossier(out, outcomes[pid].dossier, store, outcomes[pid])
        except Exception as exc:
            errors.append(f"{pid}: writing the dossier failed ({exc}); minimal dossier written")
            write_dossier(out, minimal_dossier(store, pid, "dossier could not be written"))

    # Pass 7: collection summary
    coll_llm = factory("_collection", "main")
    dossiers = [outcomes[p].dossier for p in pids]
    summary, coll_info = summarize_collection(dossiers, [outcomes[p].execution for p in pids], store, coll_llm, tel)
    tel.add_calls("_collection", records_as_dicts(coll_llm), "main")
    _write_json(out / "collection_summary.json", summary.model_dump(mode="json"))
    note, rows = _reader_aids(summary, store, pids, [outcomes[p].execution for p in pids], coll_info.get("firewall"))
    (out / "collection_summary.md").write_text(render_collection(summary, note, rows), encoding="utf-8")

    # verify the outputs on disk
    missing = []
    for pid in pids:
        try:
            PaperDossier.model_validate_json((out / "dossiers" / f"{pid}.json").read_text(encoding="utf-8"))
            if not (out / "dossiers" / f"{pid}.md").exists():
                missing.append(f"{pid}.md")
        except Exception as exc:
            missing.append(f"{pid}.json ({type(exc).__name__})")

    report = tel.report(configs, {
        "input_dir": str(Path(opts.input_dir).resolve()),
        "papers_reviewed": pids,
        "paper_filter": opts.paper_filter,
        "workers": opts.workers,
        "llm_enabled": opts.use_llm and configs.get("main") is not None,
        "dossier_paths": {p: outcomes[p].path for p in pids},
        "paper_errors": {p: outcomes[p].errors for p in pids if outcomes[p].errors},
        "paper_notes": {p: outcomes[p].notes for p in pids if outcomes[p].notes},
        "paper_stats": {p: outcomes[p].stats for p in pids},
        "firewall": {p: outcomes[p].firewall for p in pids if outcomes[p].firewall},
        "collection": coll_info,
        "missing_outputs": missing,
        "errors": errors,
        "stragglers": stragglers,
    })
    _write_json(out / "run_report.json", report)
    # a reader's view of everything above; never allowed to cost a run its outputs
    try:
        write_report(out, store, {p: outcomes[p].execution for p in pids}, report)
    except Exception as exc:
        report["errors"].append(f"report.html could not be written ({type(exc).__name__}: {exc})")
        _write_json(out / "run_report.json", report)
    return RunResult(report, outcomes, stragglers)


def clean_output(out: Path) -> None:
    """Remove previous outputs (not the evidence cache) before a fresh, non-resumed run."""
    for name in ("dossiers", "collection_summary.json", "collection_summary.md", "run_report.json", REPORT_NAME):
        target = out / name
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()


def hard_exit_if_stragglers(result: RunResult, code: int) -> None:
    """Worker threads stuck in a network call would block interpreter exit past the deadline."""
    if result.stragglers:
        os._exit(code)


def summary_line(report: dict[str, Any]) -> str:
    paths = report.get("dossier_paths", {})
    by = {k: sum(1 for v in paths.values() if v == k) for k in ("full", "deterministic", "minimal")}
    cost = report.get("estimated_usd")
    return (f"{len(paths)} dossiers ({by['full']} full, {by['deterministic']} deterministic, {by['minimal']} minimal) in "
            f"{report.get('wall_seconds')} s; tokens {report['tokens']['prompt']} in / {report['tokens']['completion']} out; "
            f"cost {'n/a' if cost is None else f'${cost:.4f}'}; missing outputs {len(report.get('missing_outputs', []))}")


def dumps(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=1, default=str)
