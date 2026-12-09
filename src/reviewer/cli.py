"""Command-line entry point.

    uv run review --input <collection dir | paper folder> --output <output dir> [--paper NAME] [--workers N]
                  [--resume] [--no-llm] [--deadline SECONDS]

--input is either a collection (one folder per paper) or a single paper folder (paper.pdf, README.md,
data/, supplements/); a single folder is reviewed as a one-paper collection named after the folder.

Writes dossiers/<paper_id>.json and .md, collection_summary.json and .md, run_report.json, and report.html (one
self-contained page with every verdict and the evidence behind each citation; `uv run review-report <output dir>`
rebuilds it from a finished run).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from reviewer.supervisor import DEFAULT_DEADLINE_S, DEFAULT_WORKERS, WAVE_DEADLINE_S, RunOptions, clean_output, hard_exit_if_stragglers, run, summary_line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="review", description="Review one scientific paper folder or a collection of them.")
    parser.add_argument("--input", required=True,
                        help="A single paper folder (paper.pdf, README.md, data/, supplements/) or a collection directory "
                             "with one such folder per paper")
    parser.add_argument("--output", required=True, help="Output directory")
    parser.add_argument("--paper", action="append", default=None,
                        help="Only review papers whose folder name contains this text (repeatable)")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="Papers reviewed in parallel")
    parser.add_argument("--resume", action="store_true", help="Reuse the evidence index and compiled checkpoints")
    parser.add_argument("--no-llm", action="store_true", help="Deterministic run: no model calls (claims quoted, not tested)")
    parser.add_argument("--deadline", type=float, default=None,
                        help=f"Seconds before unfinished papers get fallback dossiers (default: {WAVE_DEADLINE_S} per wave of "
                             f"--workers papers, at least {DEFAULT_DEADLINE_S})")
    args = parser.parse_args(argv)
    if not Path(args.input).is_dir():
        print(f"input directory not found: {args.input}", file=sys.stderr)
        return 2
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    if not args.resume:
        clean_output(out)
    result = run(RunOptions(input_dir=Path(args.input), output_dir=out, paper_filter=args.paper, workers=args.workers,
                            resume=args.resume, use_llm=not args.no_llm, deadline_s=args.deadline))
    print(summary_line(result.report))
    if not result.report.get("llm_enabled") and not args.no_llm:
        print("No language model is configured (set OPENAI_API_KEY, ANTHROPIC_API_KEY or GEMINI_API_KEY; see README.md); "
              "claims were quoted, not tested.",
              file=sys.stderr)
    code = 1 if result.report.get("missing_outputs") else 0
    sys.stdout.flush()
    hard_exit_if_stragglers(result, code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
