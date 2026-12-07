"""Pure-Python loading of R data files (.rda/.RData/.rds) via `rdata`; no R installation needed.

The same worker job also loads the other binary data-frame formats (Stata .dta, and SPSS/Parquet/
Feather when their reader is installed; see `formats.read_frame_file`), so every data frame shares one
path: parsed once in the worker pool, cached as frames, cited as `{paper}:{file}:{object}`.

Composite identifiers such as 'MRPL55@@15731' are kept raw, and parsed parts are added next to
them as '{col}__symbol' / '{col}__id' (or '__left' / '__right' when the right part is not an ID).
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

COMPOSITE = re.compile(r"^(?P<left>.+?)(?P<sep>@@|::|\|)(?P<right>[^@:|]+)$")
COMPOSITE_MIN_SHARE = 0.8
MAX_LEVELS_LISTED = 30


def _factor(obj: Any, attrs: Any, *, ordered: bool) -> Any:
    """Vectorized R factor -> pandas Categorical (rdata's own builder loops in Python per row)."""
    import numpy as np
    import pandas as pd

    levels = pd.Index([str(v) for v in attrs["levels"]])
    codes = np.ma.getdata(obj).astype(np.int64) - 1  # R codes are 1-based
    invalid = np.ma.getmaskarray(obj) | (codes < 0)
    if not levels.is_unique or (codes[~invalid] >= len(levels)).any():
        raise ValueError("factor codes do not match its levels")
    codes[invalid] = -1  # NA
    return pd.Categorical.from_codes(codes, categories=levels, ordered=ordered)


def _constructors() -> dict[str, Any]:
    from rdata.conversion import DEFAULT_CLASS_MAP

    def factor(obj, attrs):
        try:
            return _factor(obj, attrs, ordered=False)
        except Exception:
            return DEFAULT_CLASS_MAP["factor"](obj, attrs)

    def ordered(obj, attrs):
        try:
            return _factor(obj, attrs, ordered=True)
        except Exception:
            return DEFAULT_CLASS_MAP["ordered"](obj, attrs)

    return {**DEFAULT_CLASS_MAP, "factor": factor, "ordered": ordered}


def _read(path: Path) -> dict[str, Any]:
    from reviewer.ingestion.formats import R_SUFFIXES, read_frame_file

    if path.suffix.lower() not in R_SUFFIXES:
        return read_frame_file(path)
    import rdata

    if path.suffix.lower() == ".rds":
        return {path.stem: rdata.read_rds(path, constructor_dict=_constructors())}
    return dict(rdata.read_rda(path, constructor_dict=_constructors()))


def _is_textual(series) -> bool:
    import pandas as pd

    return (pd.api.types.is_object_dtype(series) or isinstance(series.dtype, pd.CategoricalDtype)
            or pd.api.types.is_string_dtype(series))


def split_composite_columns(df) -> dict[str, dict[str, Any]]:
    """Add parsed columns for composite IDs in place. Returns {column: description}.

    The split runs on the distinct values (factor levels) only and the parsed columns are stored
    as categoricals, so a 372K-row factor with 20K levels costs 20K string splits, not 372K.
    """
    import pandas as pd

    found: dict[str, dict[str, Any]] = {}
    for col in list(df.columns):
        series = df[col]
        if not _is_textual(series):
            continue
        cat = series if isinstance(series.dtype, pd.CategoricalDtype) else series.astype("category")
        levels = pd.Series(cat.cat.categories.astype(str))
        if levels.empty:
            continue
        sample = levels.head(500)
        matches = sample.str.extract(COMPOSITE.pattern)
        share = matches["sep"].notna().mean()
        if share < COMPOSITE_MIN_SHARE:
            continue
        sep = matches["sep"].mode().iloc[0]
        parts = levels.str.split(re.escape(sep), n=1, expand=True, regex=True)
        if parts.shape[1] < 2:
            continue
        right_numeric = parts[1].dropna().head(500).str.fullmatch(r"\d+").mean() >= COMPOSITE_MIN_SHARE
        left_name, right_name = (f"{col}__symbol", f"{col}__id") if right_numeric else (f"{col}__left", f"{col}__right")
        codes = cat.cat.codes.to_numpy()
        for name, part in ((left_name, parts[0]), (right_name, parts[1])):
            part_cat = pd.Categorical(part)
            mapped = part_cat.codes[codes]
            mapped[codes < 0] = -1  # missing stays missing
            df[name] = pd.Categorical.from_codes(mapped, categories=part_cat.categories)
        found[str(col)] = {"separator": sep, "parsed_columns": [left_name, right_name], "share_matching": round(float(share), 3)}
    return found


def describe_object(name: str, obj: Any) -> dict[str, Any]:
    import pandas as pd

    if isinstance(obj, pd.DataFrame):
        composite = split_composite_columns(obj)
        columns = []
        for col in obj.columns:
            s = obj[col]
            info: dict[str, Any] = {"name": str(col), "dtype": str(s.dtype), "n_null": int(s.isna().sum())}
            if _is_textual(s):
                counts = (s if isinstance(s.dtype, pd.CategoricalDtype) else s.astype(str)).value_counts()
                counts = counts[counts > 0]
                info["n_levels"] = int(counts.size)
                if counts.size <= MAX_LEVELS_LISTED:
                    info["levels"] = {str(k): int(v) for k, v in counts.items()}
                else:
                    info["top_levels"] = {str(k): int(v) for k, v in counts.head(10).items()}
            elif pd.api.types.is_numeric_dtype(s):
                desc = s.describe()
                info.update({k: (None if v != v else float(v)) for k, v in desc.items() if k in ("min", "max", "mean")})
            columns.append(info)
        return {
            "object": name, "type": "data.frame", "n_rows": int(obj.shape[0]), "n_cols": int(obj.shape[1]),
            "index_sample": [str(i) for i in obj.index[:5]], "columns": columns, "composite_ids": composite,
            "head": [[str(v)[:40] for v in row] for row in obj.head(3).itertuples(index=True)],
        }
    length = len(obj) if hasattr(obj, "__len__") else None
    return {"object": name, "type": type(obj).__name__, "length": length, "repr": repr(obj)[:300]}


def profile_rdata_job(abs_path: str, source_path: str, sha256: str, cache_dir: str) -> dict[str, Any]:
    """Worker-process entry point: parse once, cache the objects, return a JSON-safe profile."""
    from reviewer.ingestion.cache import RunCache

    start = time.perf_counter()
    try:
        objects = _read(Path(abs_path))
    except Exception as exc:
        return {"source_path": source_path, "error": f"{type(exc).__name__}: {exc}", "seconds": time.perf_counter() - start}
    parse_s = time.perf_counter() - start
    profiles = [describe_object(name, obj) for name, obj in objects.items()]  # adds parsed composite columns
    RunCache(cache_dir).save("frames", sha256, objects)
    from reviewer.ingestion.formats import frame_format

    fmt = frame_format(abs_path)
    return {
        "source_path": source_path, "format": fmt.label if fmt else "R data", "objects": profiles,
        "parse_seconds": round(parse_s, 2), "seconds": round(time.perf_counter() - start, 2), "error": None,
    }
