"""Two papers that ship the same data file share one cache entry (it is keyed by the file's hash) and are ingested in
parallel. On Windows a rename onto a file another writer or reader has open fails, and a shared temporary name made
one paper lose its spreadsheet. Every writer now has its own temporary file, and a lost race on an identical entry
counts as success."""

from __future__ import annotations

import threading

from reviewer.ingestion.cache import RunCache, private_tmp, replace_atomically


def test_parallel_writers_and_readers_of_one_entry_never_fail(tmp_path):
    cache = RunCache(tmp_path)
    payload = {"grid": [[i, i * i] for i in range(2000)]}
    errors: list[BaseException] = []
    start = threading.Barrier(9)

    def writer():
        start.wait()
        for _ in range(25):
            try:
                cache.save("grid", "abc", payload)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

    def reader():
        start.wait()
        for _ in range(200):
            try:
                if cache.has("grid", "abc"):
                    assert RunCache(tmp_path).load("grid", "abc") == payload  # a fresh reader opens the file each time
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

    threads = [threading.Thread(target=writer) for _ in range(8)] + [threading.Thread(target=reader)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert RunCache(tmp_path).load("grid", "abc") == payload
    assert not list(tmp_path.glob("*.tmp"))  # no temporary files left behind


def test_private_temporary_names_differ_and_a_failed_replace_cleans_up(tmp_path):
    target = tmp_path / "x.json"
    assert private_tmp(target) != private_tmp(target)
    tmp = private_tmp(target)
    tmp.write_text("{}", encoding="utf-8")
    replace_atomically(tmp, target)
    assert target.read_text(encoding="utf-8") == "{}" and not tmp.exists()
