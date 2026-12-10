"""Licence audit of every installed distribution: fail on any GPL-family licence (GPL, LGPL, AGPL) or an unknown one.
Writes a table to the GitHub job summary when run in Actions."""
import importlib.metadata as md
import os
import sys


def licence(dist: md.Distribution) -> str:
    meta = dist.metadata
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    classifiers = [c.split("::")[-1].strip() for c in (meta.get_all("Classifier") or []) if c.startswith("License ::")]
    if classifiers:
        return "; ".join(classifiers)
    text = (meta.get("License") or "").strip()
    return text.splitlines()[0][:60] if text else "UNKNOWN"


rows = sorted({(d.metadata["Name"], d.version, licence(d)) for d in md.distributions()}, key=lambda r: r[0].lower())
bad = [r for r in rows if "GPL" in r[2].upper() or r[2] == "UNKNOWN"]
table = ["| Package | Version | Licence |", "|---|---|---|"] + [f"| {n} | {v} | {lic} |" for n, v, lic in rows]
verdict = (f"**Licence audit: {len(rows)} packages, no GPL-family or unknown licence.**" if not bad else
           f"**Licence audit failed:** {', '.join(f'{n} ({lic})' for n, _, lic in bad)}")
if os.environ.get("GITHUB_STEP_SUMMARY"):
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
        fh.write(verdict + "\n\n" + "\n".join(table) + "\n")
print(verdict.replace("**", ""))
sys.exit(1 if bad else 0)
