"""Per-run local cache for parsed heavy data (spreadsheet grids, R data frames).

Keyed by the source file's SHA-256, so Pass 3 reloads a parsed grid in about a second instead
of re-decompressing a 24 MB workbook. The cache lives inside the run's output folder and is
written and read only by this program; pickle is used for speed and is never loaded from
anywhere else.
"""

from __future__ import annotations

import os
import pickle
import threading
import time
import uuid
from pathlib import Path
from typing import Any


def private_tmp(path: Path) -> Path:
    """A temporary name no other process or thread will use: papers that ship the same data file share a cache entry
    and are ingested in parallel."""
    return path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}-{uuid.uuid4().hex[:8]}.tmp")


def replace_atomically(tmp: Path, path: Path, *, same_content: bool = False, attempts: int = 6) -> None:
    """Move `tmp` over `path`. On Windows the rename fails while another process has `path` open (a reader of the
    same cache entry, or a virus scanner), so retry briefly; when the content is keyed by its own hash and another
    writer already put it in place, that writer's copy is as good as ours."""
    try:
        for attempt in range(attempts):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if same_content and path.exists():
                    return
                if attempt == attempts - 1:
                    raise
                time.sleep(0.05 * 2 ** attempt)
    finally:
        tmp.unlink(missing_ok=True)


class RunCache:
    def __init__(self, base_dir: str | Path):
        self.base = Path(base_dir)
        self.base.mkdir(parents=True, exist_ok=True)
        self._memory: dict[str, Any] = {}

    def _path(self, kind: str, sha256: str) -> Path:
        return self.base / f"{kind}-{sha256}.pkl"

    def has(self, kind: str, sha256: str) -> bool:
        return self._path(kind, sha256).exists()

    def save(self, kind: str, sha256: str, payload: Any) -> Path:
        path = self._path(kind, sha256)
        tmp = private_tmp(path)
        try:
            with tmp.open("wb") as fh:
                pickle.dump(payload, fh, protocol=pickle.HIGHEST_PROTOCOL)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        replace_atomically(tmp, path, same_content=True)  # keyed by the source file's hash: same key, same content
        return path

    def load(self, kind: str, sha256: str) -> Any:
        key = f"{kind}-{sha256}"
        if key not in self._memory:
            for attempt in range(6):
                try:
                    with self._path(kind, sha256).open("rb") as fh:
                        self._memory[key] = pickle.load(fh)  # noqa: S301 - our own per-run cache
                    break
                except PermissionError:  # Windows: the entry is being replaced by another writer right now
                    if attempt == 5:
                        raise
                    time.sleep(0.05 * 2 ** attempt)
        return self._memory[key]
