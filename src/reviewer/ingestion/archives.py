"""Data inside .zip archives a paper folder supplies ("S1 Data.zip").

Members that are data or text (tables, workbooks, data frames, plain text) are copied out to the run's cache, never
into the input folder, and join the paper's files under the path `<archive>/<member>`, so a citation names both the
archive and the member. Nothing in an archive is executed: code, binaries, nested archives and PDFs stay inside it.

Guards: no absolute or parent paths, no encrypted members, no resource forks (__MACOSX, dot files), a member-count
cap, per-member and total size caps counted on the bytes actually read (not the sizes the archive declares), and a
compression-ratio cap against zip bombs.
"""

from __future__ import annotations

import hashlib
import re
import zipfile
from pathlib import Path, PurePosixPath

from reviewer.ingestion.discovery import IGNORED_NAMES, DiscoveredFile, Paper, classify, classify_file, sha256_file

EXTRACT_KINDS = {"csv", "excel", "rdata", "doc"}
MAX_MEMBERS_SEEN = 5000
MAX_MEMBERS_TAKEN = 200
MAX_MEMBER_BYTES = 200 * 1024 * 1024
MAX_TOTAL_BYTES = 600 * 1024 * 1024
MAX_RATIO = 200  # uncompressed / compressed, for members over 1 MB
_UNSAFE = re.compile(r"[^\w./\-]+")


def safe_member(name: str) -> PurePosixPath | None:
    """The member's path if it is a plain relative path inside the archive, else None."""
    name = name.replace("\\", "/")
    if not name or name.endswith("/") or name.startswith("/") or re.match(r"^[A-Za-z]:", name) or "\x00" in name:
        return None
    path = PurePosixPath(name)
    if any(part in ("", ".", "..") for part in path.parts):
        return None
    if any(part.lower() in IGNORED_NAMES or part.startswith(".") for part in path.parts):
        return None
    return path


def citable(path: PurePosixPath) -> str:
    """The member path in the characters a citation anchor uses (letters, digits, '_', '.', '-', '/')."""
    return "/".join(_UNSAFE.sub("_", part).strip("_") or "_" for part in path.parts)


def _copy(zf: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path, limit: int) -> int:
    """Stream one member to `target`, stopping past `limit` bytes; returns the bytes written or -1 when too big."""
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    written = 0
    with zf.open(info) as src, tmp.open("wb") as dst:
        while block := src.read(1 << 20):
            written += len(block)
            if written > limit:
                break
            dst.write(block)
    if written > limit:
        tmp.unlink(missing_ok=True)
        return -1
    tmp.replace(target)
    return written


def expand_archives(paper: Paper, dest: Path) -> list[str]:
    """Add the data members of every .zip in `paper` to its files, extracted under `dest`. Returns warnings."""
    warnings: list[str] = []
    taken_paths = {f.source_path for f in paper.files}
    budget = MAX_TOTAL_BYTES
    for archive in [f for f in paper.files if f.source_path.lower().endswith(".zip")]:
        try:
            digest = sha256_file(archive.abs_path)
            root = dest / hashlib.sha256(f"{paper.paper_id}\x00{digest}".encode()).hexdigest()[:16]
            with zipfile.ZipFile(archive.abs_path) as zf:
                infos = zf.infolist()
                if len(infos) > MAX_MEMBERS_SEEN:
                    warnings.append(f"{archive.source_path}: {len(infos)} members, more than {MAX_MEMBERS_SEEN}; not opened")
                    continue
                taken = skipped = 0
                for info in infos:
                    member = safe_member(info.filename)
                    if member is None or info.is_dir():
                        continue
                    if classify(member.as_posix()) not in EXTRACT_KINDS:
                        continue
                    if info.flag_bits & 0x1:
                        skipped += 1
                        continue
                    big = info.file_size > 1024 * 1024
                    if (taken >= MAX_MEMBERS_TAKEN or info.file_size > min(MAX_MEMBER_BYTES, budget)
                            or (big and info.file_size > MAX_RATIO * max(info.compress_size, 1))):
                        skipped += 1
                        continue
                    rel = f"{archive.source_path}/{citable(member)}"
                    n = 2
                    while rel in taken_paths:
                        stem, dot, ext = citable(member).rpartition(".")
                        rel = f"{archive.source_path}/{stem}_{n}.{ext}" if dot else f"{archive.source_path}/{ext}_{n}"
                        n += 1
                    target = root / citable(member)
                    if not (target.is_file() and target.stat().st_size == info.file_size):
                        written = _copy(zf, info, target, min(MAX_MEMBER_BYTES, budget))
                        if written < 0:
                            skipped += 1
                            continue
                    size = target.stat().st_size
                    budget -= size
                    taken += 1
                    taken_paths.add(rel)
                    paper.files.append(DiscoveredFile(rel, target, classify_file(target, rel), size, in_archive=True))
                if taken or skipped:
                    warnings.append(f"{archive.source_path}: {taken} data member(s) read from the archive"
                                    + (f", {skipped} left inside (encrypted, too large or over the caps)" if skipped else ""))
        except (zipfile.BadZipFile, OSError, RuntimeError, ValueError, EOFError) as exc:
            warnings.append(f"{archive.source_path}: archive not readable ({type(exc).__name__}: {exc})")
    return warnings
