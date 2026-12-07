"""Lane B: Docker-only isolation for arbitrary code (supplied scripts, generated code).

Untrusted code never runs on the host. This module only (1) detects whether Docker is usable,
(2) builds the locked-down `docker run` command, and (3) emits a 'cannot_run' receipt when
isolation is unavailable. Running supplied or generated code is deferred until after M4
(M1 benchmark amendment 3), so even with Docker present no code is executed yet.

Every supplied code file gets a receipt wherever it sits (code/, data/, supplements/ or the folder root)
and whatever its language (see CODE_SUFFIXES, shared with discovery); notebooks are never run either.
"""

from __future__ import annotations

import functools
import hashlib
import shutil
import subprocess
from pathlib import Path

from reviewer.execution.receipts import ExecutionReceipt
from reviewer.ingestion.discovery import EXT_KIND

DOCKER_IMAGE = "python:3.12-slim"
CODE_SUFFIXES = frozenset(suffix for suffix, kind in EXT_KIND.items() if kind == "code")  # lower-case suffixes


@functools.lru_cache(maxsize=1)
def docker_available() -> bool:
    exe = shutil.which("docker")
    if not exe:
        return False
    try:
        return subprocess.run([exe, "info"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def build_docker_command(workdir: Path, entrypoint: list[str], *, image: str = DOCKER_IMAGE,
                         memory: str = "512m", pids: int = 64, cpus: str = "1") -> list[str]:
    """The only way this project would start untrusted code: read-only, no network, no capabilities."""
    return [
        "docker", "run", "--rm",
        "--read-only",
        "--network=none",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--pids-limit={pids}",
        f"--memory={memory}",
        f"--memory-swap={memory}",
        f"--cpus={cpus}",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
        "-v", f"{workdir.resolve()}:/work:ro",
        "-w", "/work",
        image,
        *entrypoint,
    ]


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return hashlib.sha256(str(path).encode()).hexdigest()


def cannot_run_receipt(run_id: str, test_id: str, claim_id: int | None, input_anchors: list[str], code_hash: str,
                       reason: str, detail: str | None = None) -> ExecutionReceipt:
    lane = "disabled" if reason == "isolation_unavailable" else "docker_sandbox"
    return ExecutionReceipt(run_id=run_id, test_id=test_id, claim_id=claim_id, lane=lane, input_anchors=input_anchors,
                            code_hash=code_hash, status="cannot_run", reason=reason, stderr=detail, duration_ms=0)


def supplied_code_receipts(paper_id: str, root: Path, code_files: list[str]) -> list[ExecutionReceipt]:
    """One receipt per supplied code file: indexed statically, not executed."""
    reason = "isolation_unavailable" if not docker_available() else "execution_deferred"
    detail = ("Docker is not available, so supplied code is not executed; it is indexed for file:line citations only."
              if reason == "isolation_unavailable" else
              "Supplied-code execution in the Docker sandbox is not enabled in this version; code is indexed statically.")
    out = []
    for i, rel in enumerate(sorted(dict.fromkeys(code_files)), start=1):
        out.append(cannot_run_receipt(f"R-{paper_id}-CODE{i:03d}", f"CODE{i:03d}", None, [f"{paper_id}:{rel}"],
                                      _file_hash(root / rel), reason, detail))
    return out
