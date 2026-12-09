"""Checked code: a short analysis script the compiler writes for a computation no built-in operator does.

There is no Docker here, so this is not a sandbox. It is a narrow lane with three locks:
1. a static allowlist (`check_code`): no imports, no names or attributes that start with an underscore, no file,
   process or network functions, no eval/exec/getattr, a size limit;
2. a separate Python process started in isolated mode (-I) in an empty temporary folder, with an environment
   that holds no API keys, a time limit, and builtins cut down to plain data functions;
3. only numpy, pandas, scipy.stats, scipy.optimize and math are handed in; the data arrive as DataFrames.

The script never sees a printed value of the paper (the validator rejects a script that contains one), and its
result can only confirm a claim: the comparator never counts a mismatch from model-written code against a paper.
"""

from __future__ import annotations

import ast
import json
import os
import pickle
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

MAX_CODE_CHARS = 4000
MAX_CODE_LINES = 120

PROVIDED = ("pd", "np", "stats", "optimize", "math", "tables", "df")

SAFE_BUILTINS = ("abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "frozenset", "int",
                 "isinstance", "len", "list", "map", "max", "min", "pow", "range", "reversed", "round", "set", "slice",
                 "sorted", "str", "sum", "tuple", "zip", "ValueError", "ZeroDivisionError", "KeyError", "IndexError",
                 "TypeError", "Exception", "True", "False", "None")

BLOCKED_NAMES = frozenset({
    "eval", "exec", "compile", "open", "input", "globals", "locals", "vars", "getattr", "setattr", "delattr",
    "hasattr", "breakpoint", "exit", "quit", "help", "memoryview", "type", "object", "super", "classmethod",
    "staticmethod", "property", "dir", "bytes", "bytearray", "os", "sys", "subprocess", "socket",
    "shutil", "pathlib", "importlib", "builtins", "pickle", "io", "ctypes",
})

# attributes that read or write files, start processes, reach the network, or evaluate strings as code
BLOCKED_ATTRS = frozenset({
    "eval", "query", "system", "popen", "spawn", "load", "loads", "save", "savez", "savez_compressed", "savetxt",
    "loadtxt", "genfromtxt", "fromfile", "tofile", "memmap", "fromregex", "DataSource", "lib", "ctypes", "ctypeslib",
    "os", "sys", "io", "testing", "f2py", "distutils", "show_config", "show_versions", "api", "compat", "util",
    "plotting", "style", "options", "set_option", "get_option", "reset_option", "describe_option", "option_context",
    "pipe", "applymap", "to_pickle", "to_csv", "to_excel", "to_json", "to_parquet", "to_feather", "to_hdf", "to_sql",
    "to_stata", "to_html", "to_latex", "to_markdown", "to_clipboard", "to_xml", "to_orc", "to_gbq", "dump", "dumps",
    "HDFStore", "ExcelWriter", "ExcelFile", "recfromcsv", "recfromtxt", "core", "format_map",
    # modules that library modules import and so expose as attributes, and what they lead to
    "open", "codecs", "tokenize", "linecache", "warnings", "builtins", "importlib", "subprocess", "shutil", "socket",
    "urllib", "http", "pathlib", "Path", "glob", "tempfile", "mmap", "inspect", "pickle", "marshal", "shelve",
    "webbrowser", "platform", "getpass", "signal", "threading", "multiprocessing", "concurrent", "asyncio", "environ",
    "getenv", "putenv", "modules", "path", "exec_module", "loader", "spec", "weakref", "gc", "atexit", "site",
})
# frame, code and traceback attributes reach the interpreter's internals without an underscore
BLOCKED_PREFIXES = ("gi_", "f_", "tb_", "cr_", "co_", "ag_", "func_")


def check_code(code: str) -> list[str]:
    """Static checks a script must pass before it may run. Returns the problems found (empty when it may run)."""
    if not isinstance(code, str) or not code.strip():
        return ["code is empty"]
    if len(code) > MAX_CODE_CHARS or code.count("\n") + 1 > MAX_CODE_LINES:
        return [f"code is longer than {MAX_CODE_CHARS} characters or {MAX_CODE_LINES} lines"]
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return [f"code does not parse: {exc.msg} (line {exc.lineno})"]
    errors: list[str] = []
    assigns_result = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            errors.append("import statements are not allowed (pd, np, stats, optimize and math are provided)")
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith,
                               ast.ClassDef, ast.Delete)):
            errors.append(f"{type(node).__name__} is not allowed")
        elif isinstance(node, ast.Name):
            if node.id.startswith("_"):
                errors.append(f"name {node.id!r} is not allowed (no names starting with an underscore)")
            elif node.id in BLOCKED_NAMES:
                errors.append(f"name {node.id!r} is not allowed")
            if node.id == "result" and isinstance(node.ctx, ast.Store):
                assigns_result = True
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                errors.append(f"attribute {node.attr!r} is not allowed (no attributes starting with an underscore)")
            elif node.attr.startswith(BLOCKED_PREFIXES):
                errors.append(f"attribute {node.attr!r} is not allowed (interpreter internals)")
            elif node.attr in BLOCKED_ATTRS or node.attr.startswith(("read_", "to_", "from_")):
                if node.attr not in ("to_numpy", "to_list", "to_dict", "to_frame", "to_numeric", "to_datetime",
                                     "to_timedelta", "from_records", "from_dict", "from_product", "from_arrays",
                                     "from_tuples"):
                    errors.append(f"attribute {node.attr!r} is not allowed (no file, process or string-evaluation functions)")
        elif isinstance(node, ast.FunctionDef) and node.decorator_list:
            errors.append("decorators are not allowed")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) > 300:
            errors.append("string literals longer than 300 characters are not allowed")
    if not assigns_result:
        errors.append("the code must assign the computed number to `result`")
    return list(dict.fromkeys(errors))


RUNNER = r"""
import json, math, os, pickle, sys
sys.dont_write_bytecode = True
import numpy as np
import pandas as pd
frames_path, code_path = sys.argv[1], sys.argv[2]
with open(frames_path, "rb") as fh:
    frames = pickle.load(fh)
with open(code_path, encoding="utf-8") as fh:
    code = fh.read()
import builtins
safe = {name: getattr(builtins, name) for name in NAMES}
safe["print"] = lambda *a, **k: None
ns = {"__builtins__": safe, "pd": pd, "np": np, "math": math, "tables": frames, "df": frames[0] if frames else None}
if "stats" in code or "optimize" in code:
    from scipy import optimize, stats
    ns["stats"], ns["optimize"] = stats, optimize

# Second lock, at run time: an audit hook (it cannot be removed once added) refuses every file open outside the
# Python installation, every write, process, network, ctypes and environment event, and imports of anything but the
# numeric libraries, whatever path the script found to reach them.
LIBS = tuple(os.path.normcase(os.path.realpath(p)) for p in {sys.prefix, sys.base_prefix, sys.exec_prefix})
ALLOWED_IMPORTS = ("numpy", "pandas", "scipy", "math", "cmath", "statistics", "decimal", "fractions", "numbers",
                   "datetime", "dateutil", "pytz", "tzdata", "zoneinfo", "calendar", "time", "re", "string",
                   "collections", "itertools", "functools", "operator", "copy", "heapq", "bisect", "random",
                   "warnings", "textwrap", "unicodedata", "encodings", "typing", "abc", "enum", "dataclasses")
BLOCKED_PREFIXES = ("subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.kill",
                    "os.remove", "os.unlink", "os.rename", "os.rmdir", "os.mkdir", "os.chmod", "os.chown",
                    "os.truncate", "os.link", "os.symlink", "os.putenv", "os.unsetenv", "os.startfile", "shutil.",
                    "socket.", "ctypes.", "winreg.", "webbrowser.", "urllib.", "http.", "ftplib.", "smtplib.",
                    "sys.addaudithook", "sys.settrace", "sys.setprofile", "sys._getframe", "cpython.",
                    "code.__new__", "function.__new__", "object.__setattr__", "object.__delattr__", "marshal.",
                    "pickle.find_class", "sqlite3.", "glob.", "os.listdir", "os.scandir", "os.walk", "msvcrt.",
                    "_winapi.", "mmap.")

def _inside_libs(path):
    try:
        full = os.path.normcase(os.path.realpath(os.fsdecode(path)))
    except Exception:
        return False
    return any(full == lib or full.startswith(lib + os.sep) for lib in LIBS)

def _guard(event, args):
    if event == "open":
        path, mode = args[0], args[1] if len(args) > 1 else "r"
        if isinstance(path, int) or not _inside_libs(path) or any(c in str(mode or "r") for c in "wax+"):
            raise PermissionError(f"checked code may not open {path!r}")
    elif event == "import":
        name = str(args[0])
        if not (name.startswith(ALLOWED_IMPORTS) or name.startswith("_")):
            raise PermissionError(f"checked code may not import {name!r}")
    elif event.startswith(BLOCKED_PREFIXES) or event in ("os.getenv", "os.environ"):
        raise PermissionError(f"checked code may not do {event!r}")

sys.addaudithook(_guard)
exec(compile(code, "<checked code>", "exec"), ns)
r = ns.get("result")
if isinstance(r, (pd.Series, pd.DataFrame, np.ndarray, list, tuple)):
    arr = np.asarray(r, dtype=float).ravel()
    if arr.size != 1:
        raise ValueError(f"result must be one number, got {arr.size} values")
    r = arr[0]
v = float(r)
if not math.isfinite(v):
    raise ValueError(f"result is not a finite number: {v!r}")
sys.stdout.write(json.dumps({"value": v}))
"""


class CodeError(ValueError):
    """The script was refused, failed, ran out of time, or returned no single number."""


def _child_env(home: str) -> dict[str, str]:
    """An environment with no keys or tokens: only what Python and the numeric libraries need to start."""
    keep = ("SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update({"TEMP": home, "TMP": home, "TMPDIR": home, "HOME": home, "USERPROFILE": home,
                "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONIOENCODING": "utf-8"})
    return env


def run_checked(code: str, frames: list[pd.DataFrame], timeout: float = 25.0) -> float:
    """Run one checked script on `frames` in a separate process and return the number it assigns to `result`."""
    problems = check_code(code)
    if problems:
        raise CodeError("code refused: " + "; ".join(problems[:4]))
    return _spawn(code, frames, timeout)


def _spawn(code: str, frames: list[pd.DataFrame], timeout: float) -> float:
    """The process half of run_checked, without the static check (tests use it to probe the run-time lock)."""
    with tempfile.TemporaryDirectory(prefix="checked-code-") as tmp:
        base = Path(tmp)
        (base / "frames.pkl").write_bytes(pickle.dumps(frames, protocol=pickle.HIGHEST_PROTOCOL))
        (base / "code.py.txt").write_text(code, encoding="utf-8")
        runner = RUNNER.replace("NAMES", repr(SAFE_BUILTINS), 1)
        try:
            proc = subprocess.run([sys.executable, "-I", "-B", "-c", runner, str(base / "frames.pkl"), str(base / "code.py.txt")],
                                  cwd=tmp, env=_child_env(tmp), capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as exc:
            raise CodeError(f"code ran longer than {timeout:g}s and was stopped") from exc
        if proc.returncode != 0:
            tail = (proc.stderr or "").strip().splitlines()[-1:] or ["no error message"]
            raise CodeError(f"code failed: {tail[0][:400]}")
        try:
            return float(json.loads(proc.stdout)["value"])
        except (ValueError, KeyError, TypeError) as exc:
            raise CodeError(f"code returned no number: {(proc.stdout or '')[:200]!r}") from exc


def frame_for_code(table) -> pd.DataFrame:
    """A supplied table as the script sees it: one column per table column, named by its header text (by its column
    letter when the header is blank or repeats); a column whose every non-blank cell is a number becomes numeric."""
    headers = [c.header.strip() for c in table.columns]
    counts = {h: headers.count(h) for h in headers}
    data = {}
    for c, h in zip(table.columns, headers):
        name = h if h and counts[h] == 1 else c.letter
        if name in data:
            name = f"{c.letter}: {h}"
        s = table.df[c.key]
        text = s.map(lambda v: "" if v is None or (isinstance(v, float) and v != v) else str(v).strip())
        num = pd.to_numeric(text.where(text != ""), errors="coerce")
        filled = text != ""
        data[name] = num if filled.any() and num[filled].notna().all() else text.where(filled, None)
    return pd.DataFrame(data)
