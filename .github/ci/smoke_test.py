"""CLI smoke test with no API key: build three synthetic papers (economics, machine learning, physics),
run `review --no-llm` on them, then check every output the judges would read."""
import json
import os
import subprocess
import sys
from pathlib import Path

from tests.nonbio_fixtures import make_nonbio_collection

from reviewer.adjudication.models import PaperDossier

root = Path(sys.argv[1] if len(sys.argv) > 1 else "smoke")
collection = make_nonbio_collection(root / "collection")
out = root / "output"
env = {k: v for k, v in os.environ.items() if not k.endswith(("_API_KEY", "_KEY"))}
done = subprocess.run([sys.executable, "-m", "reviewer.cli", "--input", str(collection), "--output", str(out),
                       "--no-llm", "--workers", "2"], env=env, capture_output=True, text=True, timeout=600)
print(done.stdout.strip())
assert done.returncode == 0, done.stderr[-2000:]

papers = sorted(p.name for p in collection.iterdir() if p.is_dir())
for pid in papers:
    dossier = PaperDossier.model_validate_json((out / "dossiers" / f"{pid}.json").read_text(encoding="utf-8"))
    assert dossier.paper_id == pid and dossier.main_claims, pid
    assert (out / "dossiers" / f"{pid}.md").read_text(encoding="utf-8").strip(), pid
summary = json.loads((out / "collection_summary.json").read_text(encoding="utf-8"))
report = json.loads((out / "run_report.json").read_text(encoding="utf-8"))
assert not report.get("missing_outputs"), report.get("missing_outputs")
html = (out / "report.html").read_text(encoding="utf-8")
assert html.lstrip().lower().startswith("<!doctype html") and all(pid in html for pid in papers)
(out / "report.html").unlink()
rebuilt = subprocess.run([sys.executable, "-m", "reviewer.report_html", str(out)], env=env, capture_output=True,
                         text=True, timeout=300)
assert rebuilt.returncode == 0 and (out / "report.html").exists(), rebuilt.stderr[-2000:]
print(f"smoke test passed: {len(papers)} papers, dossiers valid, collection summary with {len(summary)} keys, "
      f"report.html written and rebuilt")
