"""A worker that dies while parsing one data file breaks the whole process pool. Every file still queued in that pool
used to be lost with it (in one live run: every workbook of three papers, so their claims became untestable). Now each
lost file is parsed again on its own, in a fresh process, never in the main one."""

from __future__ import annotations

from concurrent.futures import Future
from concurrent.futures.process import BrokenProcessPool

import openpyxl

from reviewer.ingestion import ingest
from reviewer.ingestion.table_loader import profile_workbook_job


def _broken() -> Future:
    fut: Future = Future()
    fut.set_exception(BrokenProcessPool("A process in the process pool was terminated abruptly"))
    return fut


def test_a_file_lost_with_a_broken_pool_is_parsed_again_in_a_fresh_worker(tmp_path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Data"
    sheet.append(["Subject", "Score"])
    for i in range(5):
        sheet.append([f"S{i}", i * 1.5])
    path = tmp_path / "small.xlsx"
    book.save(path)
    warnings: list[str] = []
    rerun = (profile_workbook_job, (str(path), "data/small.xlsx", "c" * 64, str(tmp_path / "cache")))
    prof = ingest.heavy_result(_broken(), rerun, "data/small.xlsx", warnings)
    assert not prof.get("error") and [s["sheet"] for s in prof["sheets"]] == ["Data"]
    assert any("parsed again on its own" in w for w in warnings)


def test_a_file_lost_twice_is_reported_unparsed_and_the_run_goes_on(monkeypatch):
    def die(job, args):
        raise BrokenProcessPool("lost again")
    monkeypatch.setattr(ingest, "_rerun_isolated", die)
    prof = ingest.heavy_result(_broken(), (profile_workbook_job, ()), "data/x.xlsx", [])
    assert prof == {"error": "the worker process was lost twice (BrokenProcessPool)"}
    assert ingest.heavy_result(_broken(), None, "data/x.xlsx", []) == {"error": "the worker process parsing it was lost"}
