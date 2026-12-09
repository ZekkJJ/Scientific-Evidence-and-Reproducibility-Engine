"""Passes 1-7 for one paper and for the collection.

Per paper: (vision) -> compile -> blind execute -> compare -> blind re-check of failed tests -> errata ->
calibrate -> adjudicate -> link.
Every stage checkpoints under `<output>/_artifacts/work/<paper_id>/`. Any failure degrades the paper to
the deterministic dossier (if claims were compiled) or the minimal dossier (if not); a dossier is always
produced. Dossiers are written by the caller, never by worker threads, so a late worker cannot overwrite
a fallback that was already written.
"""

from __future__ import annotations

import json
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from reviewer.adjudication.collection import CollectionResult, deterministic_collection, generate_collection, shared_signals
from reviewer.adjudication.corrections import ErratumResolution, resolve_errata
from reviewer.adjudication.models import CollectionSummary, PaperDossier
from reviewer.adjudication.uncertainty import assess_paper
from reviewer.adjudication.verdicts import Assembled, adjudicate, deterministic_dossier, minimal_dossier
from reviewer.compiler.claims import CompiledPaper
from reviewer.compiler.methodology import compile_paper
from reviewer.compiler.recheck import recheck_failed
from reviewer.evidence.store import EvidenceStore, save_index
from reviewer.execution.run import PaperExecution, execute_and_compare
from reviewer.ingestion.cache import private_tmp, replace_atomically
from reviewer.ingestion.vision import transcribe_flagged_pages
from reviewer.linker.citations import LinkContext
from reviewer.linker.grounding import FirewallReport, firewall_collection, firewall_dossier
from reviewer.llm import LLMClient, records_as_dicts
from reviewer.telemetry import Telemetry

LLMFactory = Callable[[str, str], "LLMClient | None"]  # (paper_id or "_collection", role) -> client


@dataclass
class PaperOutcome:
    paper_id: str
    dossier: PaperDossier
    path: str  # full | deterministic | minimal
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    firewall: dict[str, Any] | None = None
    execution: PaperExecution | None = None
    stats: dict[str, Any] = field(default_factory=dict)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = private_tmp(path)
    tmp.write_text(json.dumps(payload, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
    replace_atomically(tmp, path)


def _err(stage: str, exc: BaseException) -> str:
    return f"{stage}: {type(exc).__name__}: {str(exc)[:300]}"


def load_compiled(work: Path) -> CompiledPaper | None:
    path = work / "compiled.json"
    if not path.exists():
        return None
    try:
        return CompiledPaper.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_execution(work: Path, pid: str) -> PaperExecution | None:
    path = work / "execution" / f"{pid}.json"
    if not path.exists():
        return None
    try:
        return PaperExecution.from_json(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        return None


def _stats(compiled: CompiledPaper | None, execution: PaperExecution | None) -> dict[str, Any]:
    if compiled is None:
        return {}
    statuses: dict[str, int] = {}
    for c in (execution.comparisons if execution else []):
        statuses[c.match_status] = statuses.get(c.match_status, 0) + 1
    return {"claims": len(compiled.claims), "tests_accepted": len(compiled.tests), "tests_rejected": len(compiled.rejected_tests),
            "reported_values": len(compiled.reported_values), "dropped_values": len(compiled.dropped_values),
            "errata": len(compiled.errata), "concerns": len(compiled.concerns), "comparisons": statuses,
            "receipts_not_ok": sum(1 for r in (execution.receipts if execution else []) if r.status != "ok"),
            "compiler_warnings": compiled.warnings[:20]}


def finish(pid: str, store: EvidenceStore, compiled: CompiledPaper, execution: PaperExecution | None,
           llm: LLMClient | None, tel: Telemetry, notes: list[str], errors: list[str]) -> PaperOutcome:
    """Errata -> calibration -> adjudication (or deterministic) -> linker firewall."""
    with tel.stage("adjudicate", pid):
        errata: list[ErratumResolution] = resolve_errata(compiled, store, execution)
        assessments = assess_paper(compiled, execution, errata)
        ctx = LinkContext.for_papers(store, [pid], [execution])
        assembled: Assembled | None = None
        if llm is not None:
            try:
                assembled = adjudicate(compiled, execution, errata, assessments, ctx, llm)
            except Exception as exc:
                errors.append(_err("adjudicate", exc))
        if assembled is None:
            assembled = deterministic_dossier(compiled, execution, errata, assessments, ctx)
        notes.extend(assembled.notes)
    with tel.stage("link", pid):
        dossier, report = firewall_dossier(assembled.dossier, ctx, llm, trusted=assembled.trusted,
                                           fallback_summary=assembled.fallback_summary,
                                           fallback_rationale=assembled.fallback_rationale,
                                           fallback_justification=assembled.fallback_justification,
                                           quoted=assembled.quoted)
    path = "deterministic" if dossier.degraded else "full"
    return PaperOutcome(pid, dossier, path, errors, notes, report.to_json(), execution, _stats(compiled, execution))


def review_paper(pid: str, store: EvidenceStore, artifacts: Path, llm_factory: LLMFactory, tel: Telemetry,
                 resume: bool = False) -> PaperOutcome:
    work = artifacts / "work" / pid
    work.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    notes: list[str] = []
    compiled: CompiledPaper | None = None
    execution: PaperExecution | None = None
    llm = llm_factory(pid, "main")
    vision = llm_factory(pid, "vision")
    try:
        if vision is not None:
            with tel.stage("vision", pid):
                try:
                    added = transcribe_flagged_pages(store, pid, vision, work / "renders")
                    if added:
                        save_index(store.indexes[pid], artifacts / "evidence")
                        notes.append(f"vision transcribed {len(added)} image-only page(s)")
                except Exception as exc:
                    errors.append(_err("vision", exc))
        compiled = load_compiled(work) if resume else None
        if compiled is None:
            if llm is None:
                tel.add_calls(pid, records_as_dicts(vision), "vision")
                return PaperOutcome(pid, minimal_dossier(store, pid, "no language model is configured"), "minimal", errors,
                                    ["no LLM configured: claims quoted, not tested"])
            with tel.stage("compile", pid):
                compiled = compile_paper(store, pid, llm)
            _write_json(work / "compiled.json", compiled.model_dump(mode="json"))
        if not compiled.claims:
            raise ValueError("the compiler kept no claims whose quote could be found in the paper")
        with tel.stage("execute", pid):
            execution = execute_and_compare(compiled, store, work)
        if llm is not None:
            with tel.stage("recheck", pid):
                snapshot = execution.to_json()
                try:
                    notes.extend(recheck_failed(compiled, execution, store, llm, work))
                except Exception as exc:  # the re-check is best-effort: the first comparisons stand
                    errors.append(_err("recheck", exc))
                    execution = PaperExecution.from_json(snapshot)
                    execution.save(work)
        outcome = finish(pid, store, compiled, execution, llm, tel, notes, errors)
    except Exception as exc:
        errors.append(_err("pipeline", exc))
        notes.append(traceback.format_exc(limit=3)[-1500:])
        outcome = fallback_outcome(pid, store, artifacts, errors, notes, compiled, execution, tel)
    tel.add_calls(pid, records_as_dicts(llm), "main")
    tel.add_calls(pid, records_as_dicts(vision), "vision")
    _write_json(work / "dossier.json", outcome.dossier.model_dump(mode="json"))
    return outcome


def fallback_outcome(pid: str, store: EvidenceStore, artifacts: Path, errors: list[str], notes: list[str],
                     compiled: CompiledPaper | None = None, execution: PaperExecution | None = None,
                     tel: Telemetry | None = None) -> PaperOutcome:
    """Best dossier available without any LLM call and without re-running tests."""
    work = artifacts / "work" / pid
    tel = tel or Telemetry()
    compiled = compiled or load_compiled(work)
    execution = execution or load_execution(work, pid)
    if compiled is not None and compiled.claims:
        try:
            out = finish(pid, store, compiled, execution, None, tel, notes, errors)
            out.path = "deterministic"
            return out
        except Exception as exc:
            errors.append(_err("deterministic fallback", exc))
    reason = errors[-1].split(":")[0] + " failed" if errors else "no compiled claims"
    try:
        dossier = minimal_dossier(store, pid, reason)
    except Exception as exc:  # the store itself is broken for this paper
        errors.append(_err("minimal fallback", exc))
        dossier = minimal_dossier(EvidenceStore({}, store.cache), pid, reason)
    return PaperOutcome(pid, dossier, "minimal", errors, notes, stats=_stats(compiled, execution))


# ---------------------------------------------------------------- collection


def summarize_collection(dossiers: list[PaperDossier], executions: list[PaperExecution | None], store: EvidenceStore,
                         llm: LLMClient | None, tel: Telemetry) -> tuple[CollectionSummary, dict[str, Any]]:
    pids = [d.paper_id for d in dossiers]
    info: dict[str, Any] = {"errors": [], "path": "deterministic"}
    with tel.stage("collection"):
        ctx = LinkContext.for_papers(store, pids, executions)
        try:
            signals = shared_signals(store, pids)
        except Exception as exc:
            signals = []
            info["errors"].append(_err("signals", exc))
        info["signals"] = [{"kind": s.kind, "key": s.key, "papers": list(s.papers)} for s in signals]
        result: CollectionResult | None = None
        if llm is not None and len(dossiers) > 0:
            try:
                result = generate_collection(dossiers, signals, ctx, llm)
                info["path"] = "llm"
            except Exception as exc:
                info["errors"].append(_err("collection", exc))
        if result is None:
            result = deterministic_collection(dossiers, signals, ctx)
        try:
            summary, report = firewall_collection(result.summary, ctx, llm if info["path"] == "llm" else None,
                                                  shared_signals={s.pair for s in signals})
            info["firewall"] = report.to_json()
        except Exception as exc:
            info["errors"].append(_err("collection linker", exc))
            summary = deterministic_collection(dossiers, signals, ctx).summary
    return summary, info


def now() -> float:
    return time.perf_counter()
