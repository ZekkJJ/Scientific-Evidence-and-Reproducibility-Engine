<div align="center">

# Scientific Compiler

### Automated, Traceable Peer Review and Deterministic Reproduction of Scientific Papers

*The AI that designs a check never gets to declare it passed.*

[![Python 3.12 | 3.13](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2EA44F?style=for-the-badge)](LICENSE)
[![Zero AGPL/GPL](https://img.shields.io/badge/AGPL%20%2F%20GPL-None-16A34A?style=for-the-badge)](#dependencies-licenses-and-credits)
[![Managed by uv](https://img.shields.io/badge/Managed%20by-uv-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Operators: 19 Deterministic](https://img.shields.io/badge/Operators-19%20Deterministic-0EA5E9?style=for-the-badge)](#built-in-deterministic-operators)
[![CI: 3 OS x 2 Python](https://img.shields.io/github/actions/workflow/status/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/ci.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/actions/workflows/ci.yml)
[![Coverage: 91%](https://img.shields.io/badge/Coverage-91%25-22C55E?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/actions/workflows/ci.yml)
[![Licence audit: no GPL](https://img.shields.io/badge/Licence%20Audit-No%20GPL-22C55E?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/actions/workflows/ci.yml)
[![Offline Tests: 689](https://img.shields.io/badge/Offline%20Tests-689%20Passing-22C55E?style=for-the-badge&logo=pytest&logoColor=white)](#test-suite)

[![OpenAI gpt-6.2-sol](https://img.shields.io/badge/OpenAI-gpt--6.2--sol-10A37F?style=flat-square&logo=openai&logoColor=white)](#providers-and-configuration)
[![Anthropic claude-sonnet-5-5](https://img.shields.io/badge/Anthropic-claude--sonnet--5--5-D97757?style=flat-square&logo=anthropic&logoColor=white)](#providers-and-configuration)
[![Google gemini-4-hydrogen](https://img.shields.io/badge/Google-gemini--4--hydrogen-4285F4?style=flat-square&logo=googlegemini&logoColor=white)](#providers-and-configuration)
[![Watch Demo Video](https://img.shields.io/badge/Demo%20Video-3%3A24%20Walkthrough-FF0000?style=flat-square&logo=youtube&logoColor=white)](https://youtu.be/calQoshfSi8)
[![Kaggle Writeup](https://img.shields.io/badge/Writeup-Full%20Report-20BEFF?style=flat-square&logo=kaggle&logoColor=white)](docs/kaggle_writeup.md)
[![AI Robotix Hackathon 2026](https://img.shields.io/badge/AI%20Robotix%20Hackathon-2026-6366F1?style=flat-square)](#at-a-glance)

<br/>

**[Quick Start](#quick-start)** · **[Visual Walkthrough](#visual-walkthrough)** · **[Architecture](#architecture)** · **[19 Operators](#built-in-deterministic-operators)** · **[Verdict Rules](#verdict-and-comparator-rules)** · **[Configuration](#providers-and-configuration)** · **[Benchmarks](#benchmarks-and-live-results)** · **[Reliability](#reliability-and-failure-isolation)** · **[Tests](#test-suite)**

</div>

---

## At a Glance

Ask an ordinary LLM whether a paper's data support its claims and you get a fluent answer nobody can audit, written by a model that can talk itself into agreeing. **Scientific Compiler** treats a scientific paper the way a compiler treats a program:

1. **The language model only writes blind test specifications** — never grading its own work and never seeing the printed target inside the executor.
2. **Nineteen built-in deterministic Python operators** recompute the paper's numbers directly from supplied CSV, Excel, and R (`.rda`/`.rds`) files, emitting hashed execution receipts.
3. **One trusted comparator** meets the computed and printed values under stated tolerances (the printed digits, with a labelled one-unit allowance for values printed to one significant digit); every failed test is audited by a **target-masked blind re-check** before it can count against the paper.
4. **Verdicts are bounded in code** (`Verified`, `Contradicted`, or `Cannot be assessed`), and an **assertion-level citation firewall** removes any claim or sentence whose anchor, quote, number, or entailment check fails.

| Metric | Measured Result | Evidence |
|---|---|---|
| **Single command** | One paper folder or a full collection | `uv run review --input <dir> --output <dir>` |
| **Papers tested end-to-end** | **30 papers** across 20+ scientific fields | 5 starter + 5 multi-field PLOS + 20 unseen PLOS |
| **Speed per paper** *(5-paper parallel)* | **60–78 s** (dev, snapshot 19) · **44 s** (`claude-sonnet-5-5`, latest code) · snapshot 4: **14–32 s** (`claude-sonnet-5-5`), **68–100 s** (`gpt-6.2-sol`) | [Benchmarks and Live Results](#benchmarks-and-live-results) |
| **Cost per paper** | **\$0.053–\$0.063** (dev, snapshot 19) · **\$0.50** (`claude-sonnet-5-5`, latest code, estimated) · snapshot 4: **\$0.24–\$0.33** (`sonnet` / `sol`), **\$0.011** (`gpt-6-luna`) | Recorded per paper in `run_report.json` |
| **Built-in statistical operators** | **19 deterministic operators**, plus up to 8 confirm-only checked scripts per paper (supplied author code is never executed) | [`src/reviewer/execution/operators.py`](src/reviewer/execution/operators.py) |
| **Pre-fix citation audit** | **0 fabricated citations** / **0 broken anchors** across 497 assertions & 905 anchors | [`docs/citation_audit.md`](docs/citation_audit.md) |
| **False contradictions** | **0** in the latest runs (dev snapshot 19; `claude-sonnet-5-5` latest code), every verdict audited against the files | [Benchmarks and Live Results](#benchmarks-and-live-results) |
| **Offline test suite** | **689 tests** passing with the starter data; on a fresh clone 665 pass and the 24 starter regressions skip (no key or network needed) | [Test Suite](#test-suite) |
| **License & dependencies** | **MIT**; zero AGPL or GPL packages (all versions pinned in `uv.lock`) | [Dependencies, Licenses, and Credits](#dependencies-licenses-and-credits) |

> [!IMPORTANT]
> **Every guarantee below is enforced in Python code, not merely requested in a prompt.**

| Code-Enforced Guarantee | Where It Is Enforced |
|---|---|
| **Blind execution:** the executor never sees printed target values; tests that leak their target are rejected before running | [`execution/executor.py`](src/reviewer/execution/executor.py), [`compiler/validation.py`](src/reviewer/compiler/validation.py) |
| **Single comparison boundary:** computed and printed values meet in one deterministic module only; rounding is exact, p-values never cross thresholds, counts never miss by one | [`execution/comparator.py`](src/reviewer/execution/comparator.py) |
| **Masked re-check:** every failed test is audited with every printed form of the target replaced by `[masked]` before it can stand as a contradiction | [`compiler/recheck.py`](src/reviewer/compiler/recheck.py) |
| **Bounded verdicts:** any verdict outside what the executed checks allow is clamped to the deterministic default | [`adjudication/uncertainty.py`](src/reviewer/adjudication/uncertainty.py) |
| **Zero unverified output:** every assertion must pass deterministic anchor, quote, and number checks plus a batched entailment check; failing assertions are removed | [`linker/citations.py`](src/reviewer/linker/citations.py), [`linker/grounding.py`](src/reviewer/linker/grounding.py) |
| **Interactive offline provenance:** every run writes a self-contained `report.html` with strict CSP, clickable citations, and full receipts | [`report_html.py`](src/reviewer/report_html.py) |
| **Confirm-only checked scripts:** a model-written script that holds its target is rejected; its result can verify a printed value but never count against one, and its p-value never counts either way | [`execution/checked_code.py`](src/reviewer/execution/checked_code.py), [`execution/comparator.py`](src/reviewer/execution/comparator.py) |
| **Strict isolation & Rule 5b safety:** no supplied author code executes; model-written scripts run only in a separate, locked-down Python process with no keys; no LLM call declares tools, web search, or external retrieval | [`execution/sandbox.py`](src/reviewer/execution/sandbox.py), [`llm.py`](src/reviewer/llm.py) |

---

## Visual Walkthrough

Every run generates a self-contained, zero-network **`report.html`** alongside the JSON and Markdown dossiers. Click any citation to open the exact PDF page with the quoted passage highlighted, spreadsheet cell, CSV line, or code line; click any recomputed number to inspect its full execution receipt.

> **Video walkthrough (3:24):** [Watch on YouTube (`youtu.be/calQoshfSi8`)](https://youtu.be/calQoshfSi8) · **Full Competition Writeup:** [`docs/kaggle_writeup.md`](docs/kaggle_writeup.md)

Inspect the five [open-access example dossiers and their run log](examples/multi_field_plos/README.md), or open the saved [interactive report](examples/multi_field_plos/report.html) locally.

*Screenshots below are rendered from saved runs. Paper excerpts come from an open-access paper: Iwasaki et al. (2022), PLOS ONE, CC BY, DOI `10.1371/journal.pone.0278651`.*

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/report_1_overview.png"><img src="docs/images/report_1_overview.png" alt="Run overview in report.html" width="100%"/></a>
      <br/>
      <b>1. Run Overview.</b> Starter collection (development model, snapshot 19): 5 papers in 299 s for &#36;0.26, 18 Verified, 0 Contradicted, 21 Cannot be assessed, 413 statements citation-checked; verdict totals, statements citation-checked, and per-paper verdict pills, recommendations, runtime, and cost.
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/report_2_claim.png"><img src="docs/images/report_2_claim.png" alt="Verified claim with receipts" width="100%"/></a>
      <br/>
      <b>2. Verified Claim by Raw-Data Reproduction.</b> Five blind tests recomputed sample size, mean, SD, and both range ends directly from the authors' observations; every line links to its receipt and PDF page.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/images/report_3_citation.png"><img src="docs/images/report_3_citation.png" alt="Opened citation showing highlighted PDF text" width="100%"/></a>
      <br/>
      <b>3. Opened Citation.</b> Clicking any anchor reveals the source PDF page text with the quoted passage highlighted verbatim (the two garbled characters come from the PDF's own text layer).
    </td>
    <td width="50%" valign="top">
      <a href="docs/images/report_4_receipt.png"><img src="docs/images/report_4_receipt.png" alt="Opened execution receipt in dark mode" width="100%"/></a>
      <br/>
      <b>4. Opened Execution Receipt (Dark Mode).</b> Shows the test specification, input file anchors, recomputed value (<code>13.6528</code>), operator code hash, exact comparison against printed <code>13.65</code>, and raw receipt JSON.
    </td>
  </tr>
</table>

---

## Quick Start

### Prerequisites

- [**`uv`**](https://docs.astral.sh/uv/) — installs Python `3.12` automatically (supports Python `3.12` and `3.13`). No R installation, OCR binaries, or system packages are required.
- **One API key** from OpenAI, Anthropic, or Google Gemini. Provider auto-detection picks the matching provider from whichever key is set.

> [!TIP]
> **Which key should you use?**
> - **`OPENAI_API_KEY` (`gpt-6.2-sol`) — Recommended for review quality.** Extracted the most claims across 10 papers (71 vs 42 for Sonnet), verified the most (25 vs 16), with **0 overclaims** on manual audit (~\$0.27–\$0.33/paper).
> - **`ANTHROPIC_API_KEY` (`claude-sonnet-5-5`) — Fast alternative.** 14–32 s wall time/paper at ~\$0.24–\$0.30/paper on snapshot 4; on the latest code (more calls per paper: coverage and code rounds) one starter run took 44 s/paper at an estimated \$0.50/paper and verified 22 of 30 claims.
> - **`REVIEWER_LLM_MODEL=gpt-6-luna` (with `OPENAI_API_KEY`) — Budget option.** ~\$0.011/paper, though more conservative (left 20 of 29 starter claims `Cannot be assessed`).

### Install and Run

#### macOS / Linux

```bash
git clone https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine reviewer && cd reviewer
uv sync
export OPENAI_API_KEY='<your key>'    # or ANTHROPIC_API_KEY, or GEMINI_API_KEY
uv run review --input /path/to/paper_folder --output /path/to/output
```

#### Windows PowerShell

```powershell
git clone https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine reviewer; cd reviewer
uv sync
$env:OPENAI_API_KEY = '<your key>'    # or ANTHROPIC_API_KEY, or GEMINI_API_KEY
uv run review --input 'C:\path\to\paper_folder' --output 'C:\path\to\output'
```

> [!NOTE]
> - You can alternatively place your key in a `.env` file in the working directory (see [`.env.example`](.env.example)). Shell environment variables always take precedence over `.env`.
> - Run `uv sync --compile-bytecode` once after installation to speed up cold start-ups (otherwise `pandas` and `xarray` compile bytecode on first import).

### Accepted Input Layout

`--input` automatically detects whether you passed a **single paper folder** or a **collection directory** containing multiple paper folders:

```text
single_paper_folder/             # or collection_dir/<paper_1>/, <paper_2>/, ...
├── paper.pdf                    # Main manuscript PDF
├── README.md                    # Optional dataset / supplement notes
├── data/                        # Optional: .csv, .tsv, .xlsx, .xls, .rda, .rds, .txt
└── supplements/                 # Optional: supplementary tables, scripts (.R, .py, .ipynb), docs
```

### CLI Options and Exit Codes

```bash
uv run review --input <DIR> --output <DIR> [OPTIONS]
uv run review-report <OUTPUT_DIR>          # Rebuild report.html from any finished run (offline, $0)
```

| Option | Default | Description |
|---|---|---|
| `--input DIR` | *required* | Path to one paper folder or a collection directory of paper folders |
| `--output DIR` | *required* | Output directory for dossiers, collection summary, telemetry, and `report.html` |
| `--paper TEXT` | all papers | Only review papers whose folder name contains `TEXT` (repeatable) |
| `--workers N` | `5` | Number of papers reviewed concurrently |
| `--resume` | off | Reuse cached evidence indices and compiled-claims checkpoints from a prior run in `--output` |
| `--no-llm` | off | Fully deterministic dry run with zero LLM calls (quotes claims without testing them) |
| `--deadline SECONDS` | `max(2400, 1200 × waves)` | Soft deadline after which unfinished papers receive fallback dossiers so runs never hang |

**Exit status:** `0` when every discovered paper has a valid dossier; `1` if any output is missing; `2` if `--input` does not exist. On exit, the CLI prints a one-line summary:
`5 dossiers (5 full, 0 deterministic, 0 minimal) in … s; tokens … in / … out; cost $…; missing outputs 0`.

---

## Outputs

Every run writes a structured, machine-validated output bundle:

```text
<output>/
├── report.html                      # Self-contained offline UI (verdicts, clickable citations, receipts, dark mode)
├── run_report.json                  # Models used, per-stage & per-paper timings, tokens, estimated USD, errors
├── collection_summary.json          # Cross-paper synthesis (schema-validated)
├── collection_summary.md            # Human-readable collection report
├── dossiers/
│   ├── <paper_id>.json              # Machine-readable, Pydantic-validated review dossier
│   └── <paper_id>.md                # Clean Markdown rendering of the same dossier
└── _artifacts/
    ├── evidence_index/              # Indexed anchors & parsed-table hash cache
    └── work/<paper_id>/             # Per-paper checkpoints (compiled.json, execution/, dossier.json)
```

<details>
<summary><b>Click to inspect dossier sections, <code>report.html</code> security, and <code>run_report.json</code> fields</b></summary>

#### Per-Paper Dossier Sections
Each `<paper_id>.json` and `<paper_id>.md` includes every required peer-review section:
- **Summary** (at most 150 words)
- **Main claims** (numbered, each backed by a verbatim quote and anchor)
- **Evidence check** (one bounded verdict per claim: `Verified`, `Contradicted`, or `Cannot be assessed`, plus `verification_scope` and rationale)
- **Data and code check** (categorized into *verified*, *failed*, and *could not be run*)
- **Reporting gaps** (documented methodological/reporting problems strictly separated from missing information)
- **Questions for the authors**
- **Recommendation** (`Accept`, `Minor revision`, `Major revision`, or `Reject`) with a bounded confidence level

Every assertion carries `evidence_ids` and, whenever it cites a page, a verbatim `quote`.

#### `report.html` Security & Interactivity
- Self-contained single file; **loads nothing from the network** (enforced via Content-Security-Policy) and escapes all untrusted paper text.
- Includes verdict filters, automatic light/dark mode (`prefers-color-scheme`), inline page-excerpt viewer with highlighted quotes, cell/line viewer, and expandable receipt inspector.
- Rebuildable anytime via `uv run review-report <output_dir>`. If HTML generation ever fails, the error is logged to `run_report.json` without affecting the JSON/Markdown dossiers.

#### `run_report.json` Telemetry Schema
- `models`: configured provider, preferred model, and endpoint per role; `llm_usage` logs the **actual** models that answered, with call counts and input/output tokens.
- `stage_seconds`: ingestion and collection synthesis wall time; under `papers.<paper_id>`: per-stage seconds, total seconds, `llm_calls`, tokens, and `estimated_usd`.
- `per_paper`: `wall_seconds_per_paper` (total wall time ÷ papers), `mean_paper_seconds`, `max_paper_seconds`, `estimated_usd_per_paper`, and `max_paper_usd`.
- `dossier_paths`: classifies every dossier as `full`, `deterministic` (built from checks alone if adjudication failed), or `minimal` (if compilation failed).
- `errors`, `paper_errors`, and `missing_outputs`.

</details>

---

## Architecture

Scientific Compiler runs an **8-stage pipeline** (7 per-paper passes executing in parallel across isolated workers, followed by a collection-level synthesis pass). Notice the **hard blinding wall**: printed values flow around the executor directly into the comparator, and are masked out before reaching the blind re-check.

```mermaid
flowchart TD
    IN["Paper Folder(s)<br/>paper.pdf, README.md, data/, supplements/"] --> S1

    S1["1. Ingestion & Evidence Index<br/>PDFium + Vision (image-only) + Excel/CSV/R/Code<br/>Every page, cell, and line → citable anchor"]

    S1 --> S2

    subgraph WORKER ["Per-Paper Isolated Worker (Parallel across papers)"]
        S2["2. Methodology Compiler (LLM, medium effort)<br/>Extracts claims + verbatim quotes, printed values, ≤ 20 blind tests<br/>Deterministic repair + Validator rejects target leakage or bad columns"]

        S2 -- "Blind Test Specs ONLY<br/>(no printed targets)" --> S3
        S2 -- "Printed Values<br/>(bypass executor)" --> S4

        S3["3. Blind Executor (Deterministic Python)<br/>19 built-in statistical & arithmetic operators<br/>Emits hashed ExecutionReceipts (no author code run)"]

        S3 -- "Computed Values + Receipts" --> S4

        S4["4. Trusted Comparator (Deterministic)<br/>Exact rounding, threshold-safe p-values, exact counts<br/>Detects bounds, reversals, alternative estimators, self-error guards"]

        S4 -- "Failed tests only<br/>(all target forms replaced by [masked])" --> S5
        S5["5. Blind Re-Check (LLM, medium effort)<br/>Audits failed tests without seeing printed answers<br/>method_correct · revise_sir (re-run 3→4) · schema_insufficient"]

        S4 -- "Passed / unmatched" --> S6
        S5 -- "Confirmed / revised / withdrawn" --> S6

        S6["6. Bounded Adjudicator (LLM, low effort)<br/>Derives verification_scope & clamps verdicts to allowed set<br/>Deterministic fallback if LLM call fails"]

        S6 --> S7
        S7["7. Citation Firewall (Deterministic + 1 Batched LLM Call)<br/>Verifies anchors, verbatim quotes, every number, & entailment<br/>1 repair pass → remaining failures stripped / downgraded"]
    end

    S7 --> S8["8. Collection Synthesizer (LLM + Citation Firewall)<br/>Cross-paper conflicts (≥ 2 papers) & verified shared-data signals"]
    S8 --> OUT["Outputs<br/>dossiers/*.json & *.md · collection_summary.* · run_report.json · report.html"]

    style S3 fill:#0c4a6e,stroke:#38bdf8,color:#ffffff
    style S4 fill:#14532d,stroke:#4ade80,color:#ffffff
    style S5 fill:#78350f,stroke:#fbbf24,color:#ffffff
    style S7 fill:#4c1d95,stroke:#c084fc,color:#ffffff
```

### Stage-by-Stage Engineering Breakdown

1. **Ingestion and Evidence Index** (`src/reviewer/ingestion/`, `src/reviewer/evidence/`)
   - Discovers files agnostically without knowing any paper by name and indexes every unit as a citable anchor.
   - Reads PDFs via `pypdfium2` and classifies every page's text health (`text`, `ocr_layer`, `garbled`, `raster_only`, `low_text`). Image-only pages are transcribed by the vision model (**up to 12 pages per paper**) or explicitly reported as unreadable rather than guessed.
   - Reads `.xlsx`/`.xls` via `python-calamine`, `openpyxl`, and `xlrd` (preserving exact cell coordinates even when tables start below blank header rows), CSV/TSV line by line, R `.rda`/`.rds` files via `rdata`, and scripts/READMEs line by line.
   - Reads data inside supplied `.zip` archives (`S1 Data.zip`): only tables, workbooks, data frames and text are extracted, into the run's own cache (never the input folder), and cited as `<archive>/<member>`. Guards cover path traversal, encrypted members, nested archives and zip bombs (size and ratio caps counted on the bytes actually read); code inside an archive is never extracted or run.
   - Parses large workbooks and R data files in an isolated subprocess with a content-hashed cross-paper cache. Scientific notation matches plain spelling (`1.0e+02` ↔ `100`) so row filters match either format.

2. **Methodology Compiler** (`src/reviewer/compiler/`)
   - One LLM call (plus at most one repair call) consumes paper text (explicitly marked untrusted) and a schema manifest of supplied tables, returning main claims with verbatim quotes, reported numbers, errata notices, methodological concerns, and **up to 20 blind test specifications**.
   - **Pre-validation deterministic repairs** preserve valid work without introducing leakage: whole-table citations are narrowed to exact CSV lines or sheet cells; printed numbers used as formula inputs (e.g., `18` and `149` in `"12% (18 of 149)"`) are unbound as targets rather than triggering false leakage rejections; target text inside descriptions is masked; CSV cells accept spreadsheet-style coordinates (`data.csv!E3`).
   - **Deterministic Validator** rejects any test containing its own target value, referencing nonexistent files/columns/group labels/model levels, omitting required censored-value handling (`<0.10`), declaring unused formula inputs, or reading one cell twice as both numerator and denominator. Claims whose verbatim quotes are absent from the source files are dropped.
   - **Coverage round:** printed values no accepted test checks get up to **16 extra tests**, prioritising each claim's central result and both sides of every stated comparison, with their own repair round. Tests bound to several different printed numbers at once are unbound first, so each value can be rebound to the right test.
   - **Near-miss labels:** a category label the model misspells (`mixed-anonymity` vs the data's `mixed-anonymous`) is repaired to the data's own spelling, with a warning.
   - Prompts explicitly instruct the compiler **not** to test adjusted/model-based estimates with crude recomputations or cross-validated metrics with in-sample fits.

3. **Blind Executor** (`src/reviewer/execution/executor.py`, `operators.py`, `receipts.py`)
   - Executes every validated test specification using the **19 built-in operators** without ever receiving the paper's printed answer.
   - **Complete-case rates:** when an outcome column has blank rows, the rate operator also reports the rate over complete cases; a printed value that matches only that rate is `compatible_under_assumption`, with the denominator choice documented.
   - Emits an immutable `ExecutionReceipt` recording run ID, exact input anchors, parameters, **operator source-code hash**, execution status, and computed value.
   - **Supplied code is never executed in this version**; `.R`, `.py`, and `.ipynb` files are indexed as text for `file:Lstart-Lend` citations and listed under *could not be run* (reason `isolation_unavailable` without Docker, `execution_deferred` with it: the locked-down Docker lane in `sandbox.py` is built but never called).
   - **Checked code lane** (`execution/checked_code.py`): after the coverage round, a *code round* lets the model write up to **8 short Python scripts** (operation `python_code`) for printed values no built-in operator can test, such as a median across tumour types of a per-type share, or a set operation across sheets. Each script must pass a static allowlist (no imports; no file, network or process access; no names or attributes starting with an underscore; no `eval`/`exec`/`getattr`/`query`; it must assign `result`), and a script that holds its target value is rejected. It runs in a separate `python -I -B` process in an empty temporary folder, with every key-like environment variable removed, restricted builtins, a runtime audit hook that refuses file opens outside the Python install, writes, processes, network and non-numeric imports, and a 25 s limit; it gets one trial run and one repair. **This runs model-written code on the host in a restricted process, not a container; Docker is not used.** The report shows each script's code.
   - **Confirm-only:** a script's result can verify a printed value but never contradict it. A mismatch is reported under documented problems as an *unconfirmed discrepancy* (found only by a script the compiler wrote, which may not follow the paper's exact procedure), listed with the failed checks as not counting against the claim, and the claim defaults to `Cannot be assessed`. A script's p-value never verifies or refutes a printed p-value, because its test, sidedness and sample cannot be established.

4. **Trusted Comparator** (`src/reviewer/execution/comparator.py`)
   - The single place where computed values meet printed values. Enforces exact rounding, threshold-safe p-value checking, exact count equality, bound checks (`P < 10⁻⁹⁶`), sign/ratio inversion detection (`direction_reversed`), and open-method alternative estimators (`compatible_under_assumption`).
   - Enforces domain-general sanity semantics: p-values only compare against p-values (never rates, means, or t-statistics); unsigned magnitudes paired with decrease phrasing (`"reducing … by 9%"`, `"0.355 fewer"`) compare by magnitude unless an explicit sign is present; relative differences (`"X underestimates Y by 23%"`) also check the alternate baseline; variable-prefixed group labels (`"P = 2.1"`) match computed group `"2.1"`; ambiguous 1-to-many bindings (one scalar test bound to multiple distinct printed values) are marked `unassessable` rather than counting as false mismatches.

5. **Blind Re-Check of Failed Tests** (`src/reviewer/compiler/recheck.py`)
   - Triggered only when a test fails (or returns one number bound to several distinct printed values and matches none). One LLM call per paper inspects the test spec, method excerpts, table schemas (row counts, title/footnote rows), and blind receipt with **every printed form of the target replaced by `[masked]`**.
   - Returns one of three structured outcomes:
     - `method_correct` — test faithfully implements the paper's fixed procedure; contradiction stands.
     - `revise_sir` — names the concrete defect and proposes one corrected test spec, which re-runs through the same validator → executor → comparator pipeline (both receipts are preserved; if the correction fails too, the comparison is left unchecked).
     - `schema_insufficient` — files or schema cannot express the paper's method; comparison is withdrawn to `Cannot be assessed`.
   - When a re-check shows that a test reads the wrong item, the claim's other failed tests that read the same table are left unchecked too.
   - Guards prevent contradictory re-checks: a crude test against an adjusted paper figure is never `method_correct`; resubmitting an equivalent computation after naming a defect withdraws the comparison; a `method_correct` whose own rationale describes a defect (`"a different quantity from"`, `"does not restrict to"`) is deterministically withdrawn.

6. **Bounded Adjudicator** (`src/reviewer/adjudication/`)
   - Derives each claim's `verification_scope` (`raw_reproduction`, `summary_arithmetic`, `static_inspection`, or `unassessable`), resolves errata against the supplied files (already applied vs active), and computes the legal verdict set via [`uncertainty.py`](src/reviewer/adjudication/uncertainty.py).
   - A claim is `Verified` when every part the supplied files can test was checked and matched; parts the files cannot test (participant-level data not supplied, results shown only as images, outside facts) are listed as missing information, not counted against it. A value that reproduces only under another reading (`compatible_under_assumption`) is `Verified` with the sensitivity documented; `Contradicted` needs a failed check.
   - One LLM call writes the full dossier; any verdict, recommendation, or confidence outside the allowed bounds is overwritten by the deterministic default. If the LLM call fails, a **deterministic dossier** is synthesized from the checks alone.

7. **Assertion-Level Citation Firewall** (`src/reviewer/linker/`)
   - **Deterministic gate (free):** verifies every `evidence_id` exists and belongs to the paper, every computed claim cites an intact receipt whose input anchors exist, every quote matches verbatim on clean text (fuzzy matching permitted only on OCR/vision pages), and every cited number appears verbatim in the cited source or receipt.
   - **Batched entailment gate (1 LLM call/dossier):** checks whether the cited evidence actually supports the assertion (catching *"correct quote, wrong conclusion"*). Failing assertions get one repair pass; anything still failing is **removed, never printed**, and any verdict left unsupported is downgraded to `Cannot be assessed`.
   - *Measured impact:* in one five-paper run, 316 statements were checked and 40 failed; 24 were cut and 16 were replaced with source-backed wording.

8. **Collection Synthesizer** (`src/reviewer/adjudication/collection.py`)
   - One LLM call summarizes cross-paper patterns across all generated dossiers, then passes through the same citation firewall.
   - **Strict evidence rules:** `"Shared data"` requires a programmatically detected signal (identical file hash, shared dataset accession, or named cohort); topical overlap is reported separately as `"Shared topics"`; `"Conflicting findings"` must cite evidence from at least two papers.

---

## Built-in Deterministic Operators

All **19 operators** live in [`src/reviewer/execution/operators.py`](src/reviewer/execution/operators.py). Each runs deterministically on parsed tables or cited summary inputs and hashes its own source code into the `ExecutionReceipt`.

| Category | Operator Key | What It Computes |
|---|---|---|
| **Counts & Aggregations** | `cohort_count` | Filtered population counts (with scientific-notation-safe value matching) |
| | `grouped_rate` | Event rates & proportions across groups (pooled or group-wise) |
| | `grouped_aggregate` | Group means, medians, SDs, min/max, quantiles, and IQR |
| | `sum_check` | Column or cross-cell totals (with automatic block-subtotal detection) |
| | `lookup_value` | Exact row/column table cell lookup with coordinate recording |
| | `formula` | Deterministic arithmetic expressions over cited table cells or outputs |
| | `sign_consistency` | Checks direction/sign agreement across derived quantities |
| | `log2_fold_change` | log₂ fold-change ratios between conditions |
| **Proportions & Contingency** | `binomial_se` | Binomial proportions and standard errors |
| | `binomial_test` | Exact binomial hypothesis test |
| | `contingency_test` | χ² test, Fisher's exact test, 2×2 odds ratio + Woolf CI, Mantel-Haenszel common OR + CI & CMH test |
| **Group Comparisons** | `two_group_test` | Independent two-sample t-test and Mann-Whitney U test |
| | `paired_test` | Paired t-test and Wilcoxon signed-rank test |
| | `k_group_test` | One-way ANOVA and Kruskal-Wallis H test |
| **Association & Modeling** | `correlation` | Pearson r and Spearman ρ correlations with p-values |
| | `linear_regression` | OLS coefficients, SE, t, p, CI, R² / adjusted R²; categorical predictors, interactions, and term F-tests (ANCOVA / two-way ANOVA) |
| | `logistic_regression` | Adjusted odds ratios with Wald confidence intervals, z, p; categorical reference levels & interactions |
| **Classification & Errata** | `classification_metrics` | Accuracy, precision, recall/sensitivity, specificity, and F₁ |
| | `erratum_check` | Verifies whether a cited correction/erratum is already reflected in supplied data |

---

## Citations and Traceability Audit

### Evidence Anchor Grammar

Every finding, problem, and receipt links back to an addressable anchor of the form `<paper_id>:<path>[:<locator>]`:

| Anchor Example | Exact Target |
|---|---|
| `paper_x:paper.pdf:p4` | Page 4 of the manuscript PDF |
| `paper_x:paper.pdf:p4:vision` | Vision transcription of image-only page 4 |
| `paper_x:data/results.xlsx:Sheet1!D12` | Exact cell `D12` on `Sheet1` |
| `paper_x:data/counts.csv:L3-L3` | Line 3 of `counts.csv` |
| `paper_x:code/analysis.R:L10-L25` | Lines 10–25 of an author script |
| `paper_x:data/objects.rda:GeneAlterGBM` | Named object inside an R data archive |
| `R-paper_x-T003-3819a1fc42` | Hashed execution receipt for test `T003` |

### Independent Citation Audit

Because a system checking its own citations is not independent proof, a separate AI coding-assistant session audited the dossiers line by line against the raw source files across 10 papers, using its own scripts rather than the project's resolver or models (5 starter + 5 PLOS ONE, on an earlier snapshot; full report in [`docs/citation_audit.md`](docs/citation_audit.md)):

- **Full census (497 assertions, 905 anchors):** **0 broken anchors** and **0 fabricated citations**; all 79 verbatim quotes appeared at a location the assertion cites.
- **115-assertion deep semantic sample:** uncovered 16 assertions (14%) where anchors existed but semantic meaning lagged (mostly from 5 root causes: column-label offsets, denominator mis-bindings, truncated page context, unverified group labels, and unsigned decreases). Every root cause was turned into a domain-general code fix and unit test (`B1`–`B12`).

---

## Verdict and Comparator Rules

### Bounded Verdict Rules

Every claim receives one of three labels — **`Verified`**, **`Contradicted`**, or **`Cannot be assessed`** — strictly bounded by [`src/reviewer/adjudication/uncertainty.py`](src/reviewer/adjudication/uncertainty.py):

| What the Executed Checks Found | Allowed Verdicts *(default first)* |
|---|---|
| Evidence cannot test the claim (`unassessable`) | `Cannot be assessed` |
| Tests or code exist but nothing could be compared (`static_inspection`) | `Cannot be assessed` |
| Every printed value in the claim was checked and matches | `Verified` |
| Checked values match, but other printed values in the claim went unchecked | `Verified`, `Cannot be assessed` *(default: whichever covers more values; `Verified` only if checked values carry the central result)* |
| Reproduced only under an alternative estimator left open by the methods | `Verified`, `Contradicted` *(estimator sensitivity reported)* |
| Mismatch or reversed direction in a claim-stated number, while other parts match | `Contradicted`, `Verified` |
| Only mismatches, or an active erratum not reflected in supplied files | `Contradicted` |
| ≥ 3 raw-data estimates off by one shared factor (≥ 1.2×, either direction) | `Cannot be assessed` *(never `Verified`; shared factor reported)* |
| Failed test withdrawn by blind re-check (or correction failed too), other parts match | `Cannot be assessed`, `Verified` |
| Failed check on a value printed *beside* the claim rather than *in* the claim statement | `Cannot be assessed`, `Verified` *(discrepancy reported with caveat)* |
| Failed statistic whose computation is only cited (`"as outlined by..."`) or unstated | `Cannot be assessed` *(discrepancy reported, not counted as contradiction)* |
| Row count of a supplied table differs from a cohort total printed in text | `Cannot be assessed`, `Verified` *(coverage gap)* |
| Cell lookup misses printed value while that value sits in another cell of the same table | Not compared *(treated as no test run; both cells named)* |

> [!NOTE]
> **Every number in a claim counts** (skipping years and identifiers like `IDH1`), so a claim like *"626 patients … 83% … 63%"* can never be marked `Verified` on `626` alone. Printed inputs of a matching check (`18` and `149` in `"12% (18 of 149)"`) count as checked. Non-decisive discrepancies are still surfaced as *unconfirmed discrepancies* with explicit caveats; unexecuted code and superseded errata values never count against a claim.

#### Case Study: Judgment Under Uncertainty (Strittmatter et al., 1993)
Strittmatter et al. print Z = 2.44 for the APOE-ε4 allele frequency difference between patients (0.50 ± 0.06) and controls (0.16 ± 0.03). The frequencies and standard errors reproduce, whereas a standard independent-SE Z-test gives 4.855 (5.07 from printed rounded SEs). Because the paper states only that it *"applied the Z statistic as outlined by Schellenberg et al. (17)"*, any formula is an assumption. In live snapshot-4 runs, both `gpt-6.2-sol` and `claude-sonnet-5-5` blind re-checks classified the procedure as **`cited_only`** (quoting that sentence verbatim), leaving the claim **`Cannot be assessed`** while documenting the exact numerical discrepancy among the dossier's problems.

### Comparator Precision Rules

Built in [`src/reviewer/execution/comparator.py`](src/reviewer/execution/comparator.py) never to round a genuine error away:

| Quantity Type | Exact Match | `"Close, does not round"` *(counts as agreement & flagged)* | Never Close *(Mismatch)* |
|---|---|---|---|
| **Continuous estimate** *(mean, slope, %)* | Rounds to printed digits (`73%` ↔ `0.7287`; `4.6 × 10⁻⁵` ↔ `4.62e-5`) | Within 1 unit of last printed digit, or within 1% | Anything further |
| **p-value** | Rounds to printed digits | Within margin **and** on the same side of every threshold (`0.1`, `0.05`, `0.01`, `0.005`, `0.001`, `0.0001`) | Crossing any threshold (e.g., printed `0.049` vs recomputed `0.0504`) |
| **Exact count** | Strictly equal (`2410 == 2410`) | **Never** | Off by even 1 (caught `7,001` vs `7,011`, which 1% tolerance would have excused) |
| **Hedged / approximate** (*"nearly 50%"*, `"~3"`) | Within 10% | — | Any p-value crossing a significance threshold |
| **Shared constant factor** (≥ 3 raw estimates) | — | — | Never `Verified`; `Cannot be assessed` if factor ≥ 1.2× (values < 1.2× remain mismatches; counts & p-values never grouped) |
| **Checked script** (`python_code`) | Verifies the printed value | — | Never counts against the claim: reported as an unconfirmed discrepancy. A script's p-value never counts either way (Strittmatter regression: a script's unpooled two-proportion z test gives p ≈ 1.2 × 10⁻⁶ against the printed `P = 0.014`, reported as unconfirmed, never a contradiction) |
| **Double-failed re-check** | — | — | If a re-check correction also fails, left unchecked (even if both miss on the same side) and raised as an author question |

### Guards Against Our Own Errors

Every guard below originated in a live-run audit, names zero papers, and has a dedicated unit test. None widens what counts as a match — each isolates a recognizable reviewer/test error while keeping the note in the dossier:

| Guard | Reviewer Mistake It Prevents |
|---|---|
| **Wrong cell** | Shifted row/column lookup when the printed value sits in another cell of the same table (names both cells) |
| **Coverage gap** | Counting rows in a subset table (e.g., mutated patients only) against a full-cohort total in prose |
| **Complement** | Grading a false-positive rate (`0.86%`) against a printed specificity (`>99%`) |
| **Subtotal rows** | Summing a column together with its own block-ending subtotal rows (`2010` vs `1005`) |
| **Bound beside a match** | Grading a matched correlation (`rho > 0.96`) against the neighboring `P < 0.001` bound |
| **Unit scale** | Grading picometres (`48000`) against a unit-labeled bound in nanometres (`< 50 nm`) |
| **Withdrawn by re-check** | Counting a failed test after the blind re-check diagnosed a misreading of the paper |
| **Guessed model coding** | Contradicting a claim solely from a logistic, adjusted linear, or Mantel-Haenszel mismatch where reference levels/covariates aren't fully stated |
| **Wrong unit of analysis** | Recomputing a mean/SD across all observations instead of one value per participant (`n` mismatch) |
| **Arithmetic after exclusion** | Combining numbers printed in separate places across pre- and post-exclusion denominators (e.g., 21 vs 22 tumours) |
| **Wrong quantity (p-value)** | Comparing a printed p-value (`P < 10⁻⁹⁶`, even without a `"P"` prefix) against a non-p metric like median sensitivity (`0.70`) |
| **Wrong class sizes** | Recomputing an accuracy from per-class recalls with equal class sizes where the paper's classes differ (`72/72` vs `144/72`) |
| **Part of a printed form** | Grading one end of a printed range as the value, a number read from a flattened figure grid, a printed number that is a group label (`P = 2.1`), or the printed value used as a formula input |
| **Stated range** | Treating a value inside a printed `"12 to 15%"` range as a miss (it is a match) |
| **Denominator from a list** | A rate whose denominator is only the IDs an events table lists |
| **Unit prefix** | `596.9` for `0.6`, or nm against µm |
| **Nominal size** | `"200 nm"` beads measured as `210` |
| **Other weights** | A weighted mean recomputed under weights the paper did not use |
| **Self-declared departure** | A test whose own stated assumptions say it departs from the paper's method |

---

## Providers and Configuration

Set **one** provider key; the client detects the provider automatically in the order below:

| Priority | Environment Variable | Provider & API | Default Model *(fallbacks in order)* | Listed Price *(USD / 1M in · out)* |
|---|---|---|---|---|
| 1 | `OPENAI_API_KEY` | OpenAI — Chat Completions (`openai` SDK) | **`gpt-6.2-sol`** (`gpt-6.1-terra`, `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.1`) | `$2.00` / `$10.00` |
| 2 | `ANTHROPIC_API_KEY` | Anthropic — Messages API, streamed (`anthropic` SDK) | **`claude-sonnet-5-5`** (`claude-sonnet-5`, `claude-haiku-5-5`) | `$2.00` / `$10.00` |
| 3 | `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Google — Gemini OpenAI-compatible endpoint | **`gemini-4-hydrogen`** (`gemini-3.8-flash`, `gemini-flash-latest`) | `$1.50` / `$7.50` |
| 4 | `NEURALWATT_API_KEY` | Neuralwatt — OpenAI-compatible *(development)* | **`deepseek-v4.1-flash`** | `$0.15` / `$0.60` |

*Listed prices are as of 2026-12-07 and are used solely for cost estimation in `run_report.json`. With multiple keys present, the priority order above decides unless `REVIEWER_LLM_PROVIDER` is set.*

### Runtime Model Discovery, Effort Routing, and Parameter Portability

- **Automatic model discovery:** Because model IDs deprecate faster than code (e.g., `gpt-5` sunset 2026-12-11, `gemini-2.5` sunset 2026-12-01), the first call lists models accessible to your key (zero tokens) and selects the first available default or newest matching family release (`gpt-*-sol`, `claude-sonnet-*`, `gemini-*-hydrogen`, `gemini-*-flash`). Missing/unauthorized models automatically step to the next fallback and stick for the run. Set `REVIEWER_LLM_MODEL` to pin a single exact ID.
- **Role-based reasoning effort:** Claim extraction and the blind re-check run at `medium` effort; adjudication, entailment, citation repair, vision, and collection synthesis run at `low`. If reasoning exhausts the output budget (empty reply or truncated JSON), the call immediately retries at the provider's lowest effort (`low` on OpenAI/Anthropic, `minimal` on Gemini) and remembers that ceiling for subsequent calls of the same role.
- **Provider-native parameter adaptation:** OpenAI receives `max_completion_tokens`, JSON mode, and no `temperature`; Anthropic uses native streamed Messages API with `output_config.effort` and system-prompt caching; Gemini receives `max_tokens` with prompt-enforced JSON. If any endpoint rejects a parameter (HTTP `400`/`422`), the client adapts or drops it, retries, remembers the adaptation, and logs it in `run_report.json`.
- **Rate-limit resilience:** HTTP `429`, `503`, and `529` pause all workers sharing that provider with growing back-off (`10 → 20 → 40 → 60 s`, or `Retry-After`) for up to 7 minutes per call, making low-quota keys slower rather than degraded.
- **Zero tools / zero web access:** No LLM request ever declares tools, function calling, or retrieval (`src/reviewer/llm.py`), enforcing Rule 5b by construction.

### Environment Variables Reference

| Variable | Default | Purpose |
|---|---|---|
| `REVIEWER_LLM_PROVIDER` | auto-detected from keys | Force `openai`, `anthropic`, `gemini`, or `neuralwatt` |
| `REVIEWER_LLM_MODEL` | runtime discovery | Pin one exact model ID (disables listing & fallback) |
| `REVIEWER_LLM_API_KEY` | none | Pass key directly; prefix (`sk-ant-`, `AIza`/`AQ.`, `sk-`) infers provider |
| `REVIEWER_LLM_API_KEY_ENV` | provider default | Read API key from a custom environment variable name |
| `REVIEWER_LLM_BASE_URL` | provider endpoint | Point at any custom OpenAI-compatible gateway or local server |
| `REVIEWER_LLM_REASONING_EFFORT` | `medium` (compile/re-check), `low` (rest) | Override reasoning effort globally across all calls |
| `REVIEWER_LLM_MAX_TOKENS` | `64000` | Output ceiling per call including reasoning (only actual tokens bill) |
| `REVIEWER_LLM_PRICE_INPUT_PER_MTOK` | model listed price | Custom input USD / 1M tokens for `run_report.json` cost reporting |
| `REVIEWER_LLM_PRICE_OUTPUT_PER_MTOK` | model listed price | Custom output USD / 1M tokens for `run_report.json` cost reporting |
| `REVIEWER_LLM_DISCOVER` | `1` | Set to `0` to skip runtime model listing and walk defaults directly |
| `VISION_*` *(same suffixes)* | main provider & model (`16000` max tokens) | Optional dedicated vision model for transcribing image-only PDF pages |

<details>
<summary><b>Using a custom OpenAI-compatible server or local model</b></summary>

```bash
export REVIEWER_LLM_BASE_URL=http://localhost:8000/v1
export REVIEWER_LLM_MODEL=<model id>
export REVIEWER_LLM_API_KEY=<key>
```

*(On PowerShell, use `$env:NAME = 'value'`.)* Custom endpoints receive standard parameters only (adapted automatically if rejected). Reported cost is `null` unless both `REVIEWER_LLM_PRICE_*` variables are supplied; it is never guessed. For `VISION_*`, ensure the chosen model accepts images, otherwise image-only pages are marked unreadable.

Portability is verified offline in [`tests/unit/test_providers.py`](tests/unit/test_providers.py) (real OpenAI and Anthropic SDKs against mock servers) and [`tests/unit/test_llm_portability.py`](tests/unit/test_llm_portability.py) (rejecting each parameter in turn).

</details>

---

## Benchmarks and Live Results

All measurements below were recorded on **2026-12-09** on a Windows 11 laptop (`AMD Ryzen 7 8845HS`, 8 cores, 15 GB RAM, Python 3.12). Every collection ran as a single command with 5 papers in parallel.

### 1. Judges' Providers (10 Papers: 5 Starter + 5 Multi-Field PLOS)

**Latest code, `claude-sonnet-5-5`, 5 starter papers:** 5/5 full dossiers, 0 errors, 40 model calls (7–9 per paper, 2 for the collection), 738k input / 103k output tokens. **22 Verified · 0 Contradicted · 8 Cannot be assessed** (30 claims), 29 documented problems. Wall time **221 s** (44 s/paper; papers 122–187 s each). Estimated cost **\$2.51** (**\$0.50/paper**, max \$0.67), from token counts at the listed \$2 / \$10 per million tokens. Earlier runs since the checked code lane verified 21 of 27, 26 of 31, 23 of 28 and 21 of 28 claims; claim extraction varies from run to run.

> [!NOTE]
> These calls went through a local test harness that routes the model calls via the Claude Code CLI on a subscription (not in the repository), not an API key; the pipeline code was the same as with a key.

**Latest changes** (measured by the run above):

- The citation check judges a documented problem on the facts it rests on (the paper need not admit it), and rejects a "discrepancy" that the cited evidence itself explains, such as filtering steps, a possible versus an observed range, or parts that add up.
- A repair may never claim that the paper "does not show" something; an unsupported part is left out instead.
- Repair and check excerpts centre on the numbers an assertion states as well as on its quotes; missing numbers were the cause of most lost documented problems.
- A number the compiler folds into a claim's paraphrase from another page no longer counts against the claim, which stops a false Contradicted.
- A claim that states a trend or a shape ("rose to a maximum, then fell") is not Verified when only values beside it matched, such as a mean and an SD. Replayed over 248 saved claims, the rule changes exactly 2, both correctly.
- The compiler prefers recomputation over reading a number back from a supplied table that copies the paper (Meigs: all three net reclassification improvements are recomputed from the Table 4 counts, and C statistics are checked against their confidence-interval midpoints), and before raising a discrepancy it checks that the paper does not explain it.
- A supplied zip containing a README or other text file no longer crashes context building (it had left that paper with a minimal dossier); the documents block has a 36,000-character budget, READMEs first.
- The compile and adjudicator prompts name more kinds of interpretation error: a statistic described as something it is not (a relative measure read as a share of subjects), a predictor measured after the outcome it predicts, and two tables that print different values for the same quantity.
- A discrepancy found only by a model-written script is no longer listed under documented problems; it stays in the data and code check, marked as not counting against the claim.

A hand audit of the latest run, by independent AI agents reading each paper, rated its 29 documented problems as 17 correct, 6 correct but trivial, 3 overstated and 3 wrong; two of the wrong ones were discrepancies found only by a model-written script, which the latest code no longer lists as documented problems. Of its 22 Verified verdicts, 14 were justified and 8 too generous, mostly a looked-up value counted as a check; none was too harsh. These counts are within run-to-run variation of the run just before the last prompt change (25 documented problems, 17 correct; 21 Verified, 14 justified). The latest run also documented a problem no earlier run found: Meigs et al. collected family history at the sixth examination (1995 to 1998) but use it to predict periods starting in 1971 and 1979, so it is partly measured after the outcome it predicts.

**Audit of an earlier `claude-sonnet-5-5` starter run:** ten AI agents checked all 27 verdicts against the papers and data, with a second agent trying to refute each finding. They found **zero false `Verified` verdicts**; the errors were 4 claims left `Cannot be assessed` that should have been `Verified`. Fixes: a printed percent written as a proportion (`75%` as `0.75`) is restored instead of dropped; a row label cut short in the table summary selects its row when it begins exactly one row's label; lookups of a supplied table are worded "looked up", not "recomputed"; "a blind re-check found the test follows the paper's described method" is written only when the paper states the method (not when it only cites another paper); the scope sentence no longer claims observation-level data is missing; and the adjudicator never writes "all figures reproduce" while values went unchecked.

**Snapshot 4, both judges' providers:**

Measured on code snapshot 4 (an earlier snapshot of the submitted code; later snapshots added operators, judgment guards, and `report.html` without re-running paid providers). **All 20 dossiers on `gpt-6.2-sol` and `claude-sonnet-5-5` were complete (`0` degraded).**

| Model (`KEY`) | Collection | Total Wall Time | Wall / Paper | Per-Paper Pipeline | Total Cost | Cost / Paper | Claims | Verified | Cannot Be Assessed | Contradicted |
|---|---|---|---|---|---|---|---|---|---|---|
| **`gpt-6.2-sol`** (`OPENAI_API_KEY`, default) | Starter (5) | 341 s | 68 s | 184–458 s | \$1.36 | **\$0.27** | 37 | **10** | 27 | 0 |
| | Multi-field (5) | 499 s | 100 s | 184–458 s | \$1.63 | **\$0.33** | 34 | **15** | 19 | 0 |
| **`claude-sonnet-5-5`** (`ANTHROPIC_API_KEY`, fast) | Starter (5) | 71 s | **14 s** | 37–48 s | \$1.21 | **\$0.24** | 21 | **11** | 10 | 0 |
| | Multi-field (5) | 158 s | **32 s** | 37–141 s* | \$1.51 | **\$0.30** | 21 | **5** | 16 | 0 |
| **`gpt-6-luna`** *(budget; earlier code)* | Starter (5) | 124 s | 25 s | — | \$0.056 | **\$0.011** | 29 | 9 | 20 | 0 |

*\*141 s was a single mathematical-finance theory paper; the other 4 finished in 37–48 s.*

**Manual audit of every `Verified` claim:**
- **`gpt-6.2-sol` (25 Verified):** ~20 fully sound, 5 partial (multi-part claim with one part checked and scope explicitly stated, e.g., *"This verifies the selection counts, not assay repeatability"*), **0 overclaimed**.
- **`claude-sonnet-5-5` (16 Verified):** 11 fully sound, 4 partial, **1 overclaimed** (Herbicide claim 5: only the leaching value was recomputed; the main PRE contrast was not).

### 2. Single-Paper Runs (Latency & Cost)

Measured one paper at a time on a starter paper (Cohen et al., 2018) and an agricultural-science PLOS paper (Herbicide, 2015). Times reflect the paper's own pipeline (`papers.<paper_id>`); ingestion + collection summary add 8–20 s and at most \$0.02.

| Model | Cohen et al. (2018) | Herbicide (2015) | Notes |
|---|---|---|---|
| `gpt-6.2-sol` (`OPENAI_API_KEY`, default) | 233 s · **\$0.21** | 203 s · **\$0.23** | Designed 16 blind tests on each paper |
| `gpt-6-luna` (`OPENAI_API_KEY`, budget) | 88 s · **\$0.011** | 96 s · **\$0.012** | Designed 11–13 tests; 4/5 starter papers Low confidence |
| `claude-sonnet-5-5` (`ANTHROPIC_API_KEY`, default) | **37 s** · \$0.16 | **40 s** · \$0.17 | Fastest high-quality provider |
| `claude-haiku-5-5` (`ANTHROPIC_API_KEY`, fallback) | 55 s · \$0.014 | 96 s · \$0.021 | Last Anthropic fallback |

### 3. Development Provider (Snapshot 19) & Gemini

Measured with Neuralwatt (`deepseek-v4.1-flash`, listed \$0.15/\$0.60 per 1M tokens, `reasoning_effort=low`, re-check without reasoning):

| Metric | Starter Collection (5 papers) | Multi-Field Collection (5 papers) |
|---|---|---|
| **Wall time** | **299 s** (60 s/paper; papers 223–264 s each) | **388 s** (78 s/paper; papers 226–358 s each) |
| **Estimated cost** | **\$0.264** (\$0.053/paper, max \$0.067; 547k in / 304k out) | **\$0.316** (\$0.063/paper, max \$0.071; 554k in / 388k out) |
| **Outputs** | 5/5 full dossiers, 413 statements citation-checked | 5/5 full dossiers |
| **Verdicts (snapshot 19)** | 18 Verified · 0 Contradicted · 21 Cannot be assessed (39 claims) | 21 Verified · 0 Contradicted · 17 Cannot be assessed (38 claims) |

Every verdict of these runs was audited against the files: **no false contradiction remains**. Claim selection varies between runs: three consecutive starter runs (snapshots 17 to 19) gave **22, 21 and 18 Verified, with 0 contradictions each time**; the spread comes from which claims the model selects, not from the checks. In the final starter run, 12 of the 21 `Cannot be assessed` are claims the folder cannot test (model estimates needing participant-level data that is not supplied, results shown only as images, outside facts). Every main claim is listed (38–39 per collection); those the folder cannot test are marked `Cannot be assessed`.

- **Gemini (`gemini-4-hydrogen`):** Measured once on the 5 starter papers *before* rate-limit back-off was added: **252 s**, **\$0.655 total** (**\$0.131/paper**; 197k in / 48k out). A low-quota key caused 6 of 19 calls to hit HTTP 429 (3 deterministic fallbacks); the 7-minute back-off added since prevents premature degradation on low quotas.

### 4. Generalization Beyond Starter Papers (25 Open-Access PLOS Papers)

To verify domain-agnostic behavior without any paper-specific rules or prompts, Scientific Compiler ran on **25 open-access PLOS papers** (24 PLOS ONE, 1 PLOS Biology) with supplied author data and scripts:

- **5-paper multi-field collection:** organizational behavior, experimental optics, agricultural/environmental science, mathematical finance, and sports biomechanics.
- **20-paper unseen collection:** infection epidemiology, radiation oncology, virology, experimental economics, marine biology, computational linguistics, materials science, analytical chemistry, and more — on the code one step before the final (snapshot 17): **149 claims, 38 Verified · 7 Contradicted · 104 Cannot be assessed**, in **953 s** (48 s amortized / 109–303 s per paper) for **\$1.09 total (\$0.054/paper)** on the development provider. 19 of 20 dossiers were full; one paper got a minimal dossier when the model's reply was cut off at its output limit, which now gets one shorter retry.

Each of the 7 contradictions was audited. **4 are real discrepancies in the papers' own numbers** and recompute the same on every run; the other 3 were false (one paper's accuracy recomputed with equal class sizes where the paper's are 144 and 72) and are fixed in the latest code, with a unit test.

| Unseen PLOS Paper | What the Paper Printed | What Scientific Compiler Found in the Data |
|---|---|---|
| **Radiotherapy & oral mucositis** | Age range: **32–73 years** | The supplied cohort's youngest patient is **21**; cohort size, median age, upper bound and grade distribution match |
| **Risk aversion & job offers** | Paired comparison of two salary offers: **t = −8.08** | The same paired comparison gives **t = −38.92**, while the means, SDs, medians and the p-value bound all reproduce |
| **Risk aversion & job offers** | **18%** always stay home, **21%** always leave | The data flag **19.2%** and **22.3%** of the 7,216 analyzed participants; sample size and the 13.5% exclusion rate reproduce |
| **California carbon budget** | Default range: **34%** of the mean | Recomputes to **31.2%**; the maximum, mean and alternative percentage match |

---

## Reliability and Failure Isolation

A missing review scores zero for that paper. Every layer is engineered so every paper exits with a schema-valid dossier:

- **Per-paper isolation:** Each paper runs in its own worker with an independent LLM client and checkpoint directory (`_artifacts/work/<paper_id>/`). A failure degrades only that paper (`full` → `deterministic` → `minimal`).
- **Soft deadline (`--deadline`):** Papers still running past the deadline receive fallback dossiers and the process exits cleanly instead of hanging on a stalled HTTP call.
- **Checkpoint resume (`--resume`):** Reuses saved evidence indices and compiled claims in `--output`.
- **Atomic cross-paper table cache:** Papers shipping identical data files share one hash-keyed cache entry written to unique temp files and atomically renamed (with Windows file-busy retry).
- **Pre-exit output validation:** The supervisor verifies valid JSON and Markdown output for every discovered paper before returning exit code `0`.
- **Self-healing model calls:** Invalid JSON retries once with the Pydantic error; reasoning budget exhaustion drops to minimum effort; rejected parameters adapt and persist; HTTP `429`/`503`/`529` trigger provider-wide back-off up to 7 minutes; if a re-check call fails, original comparisons stand unchanged.
- **Truncated replies:** a reply cut off at the output limit gets one shorter retry instead of a fallback dossier.
- **Battle-tested under live failure (`HTTP 402`):** When the development account ran out of credit during a 20-paper run, every later API call returned HTTP 402 — yet **all 20 dossiers were written** (4 full, 2 deterministic, 14 minimal), `missing_outputs` was **0**, and every error was logged in `run_report.json`. *(That run is not used as a quality benchmark.)*

---

## Documented Failures

Full pre-fix and post-fix traces live in [**`docs/documented_failure.md`**](docs/documented_failure.md).

In our first live run on the starter papers (2026-12-07), **three claims came out `Contradicted` even though the authors' numbers were right**. Every test passed the validator and the comparator correctly detected a difference — the tests themselves had misread the papers:

| Paper & Claim | What the Test Misread | Pre-Fix Result vs Printed | Post-Fix (After Blind Re-Check) |
|---|---|---|---|
| **Parsons et al. (2008), C8** | Divided 11 altered samples by the 11 rows of an altered-only table instead of the 22 samples in the footnote | `100%` vs `50%` *(False Contradicted)* | Diagnosed defect → **`0.50`** (`Verified`, both receipts kept) |
| **Meigs et al. (2008), C6** | Two net reclassification improvements omitted cells of the reclassification table | `-0.907` & `1.328` vs `2.60%` & `2.13%` *(False Contradicted)* | Diagnosed defect → **`2.598%` & `2.130%`** (`Verified`) |
| **Cohen et al. (2018), C8** | Filter failed to exclude healthy controls from the cancer cohort | `1617` vs `805` *(False Contradicted)* | Diagnosed defect → **`805`** (`Verified`) |

**The Fix:** We added **Stage 5 (Target-Masked Blind Re-Check)** plus a validator rule banning unused formula inputs. On live re-run, without ever seeing a target number, the blind re-check identified the defect in all 4 misread tests and produced exact reproductions, while confirming a 5th failed test (`Parsons C6`: `1.441` vs `1.51` mutations/Mb) as following the paper's method.

<details>
<summary><b>Click to read later failure modes turned into general rules (2026-12-09)</b></summary>

Each case below became a domain-general rule (zero paper names) and a permanent unit test:

- **Meigs, claim 7 (self-denominator):** Group count divided by itself (`100%` vs `24.9%`); re-check named the bug but resubmitted the same formula. *Fix:* validator rejects formulas reading the same cell for two inputs, and re-checks that name a defect without changing the computation withdraw the comparison.
- **Cohen, claim 1 (subtotal double-counting):** Column summed with its own subtotal rows (`2010` vs `1005`). *Fix:* `sum_check` detects block-ending subtotals automatically.
- **Cohen, claim 2 (complement rate):** Controls' false-positive rate (`0.86%`) graded against printed specificity (`>99%`). *Fix:* complement guard sets the mismatch aside with an explanatory note.
- **Parsons, claim 2 (hedged value):** `47.4%` graded strictly against `"nearly 50%"`. *Fix:* explicitly hedged estimates match within 10% (never loosening p-value thresholds).
- **Multi-field PLOS papers:** Exposed four general comparator rules — unsigned decrease phrasing, variable-prefixed group labels (`"P = 2.1"`), a bound adjacent to a matched value (`rho > 0.96, P < 0.001`), and power-of-1000 unit slips (`48000 pm` vs `< 50 nm`).
- **Early proportion-scale slip (Meigs):** Operator returned `0.0408` while compiler left scale as `raw`, comparing `0.0408` literally against printed `4.1%`. *Fix:* when a `raw` result in `[-1, 1]` fails literally against a printed percent, the comparator also tests the proportion reading and tags matches as `"read as a proportion of the printed percent"` ([`tests/unit/test_execution.py`](tests/unit/test_execution.py)).
- **Remaining risk:** The re-check is still an LLM judgment (a wrongly withdrawn contradiction safely lands on `Cannot be assessed`, never `Verified`), and our manual audit noted occasional `Verified` claims resting on partial trend/direction checks.

</details>

---

## Repository Structure

```text
Scientific-Evidence-and-Reproducibility-Engine/
├── pyproject.toml                   # Package metadata, entry points (review, review-report), dependencies
├── uv.lock                          # Fully pinned lockfile
├── .env.example                     # Safe environment variable template (zero credentials)
├── LICENSE                          # MIT License
├── src/reviewer/
│   ├── cli.py                       # CLI entry point (review)
│   ├── pipeline.py                  # Single-paper 7-pass orchestrator
│   ├── supervisor.py                # Parallel worker pool, deadlines, isolation, output validation
│   ├── llm.py                       # Multi-provider client, model discovery, effort routing, back-off (no tools)
│   ├── telemetry.py                 # Timings, token accounting, cost estimation (run_report.json)
│   ├── renderer.py                  # Dossier & collection Markdown rendering
│   ├── report_html.py               # Offline self-contained report.html builder (review-report)
│   ├── sources.py                   # Source snippet & receipt formatting for HTML provenance
│   ├── textnorm.py                  # Text & numeric normalization helpers
│   ├── ingestion/                   # Discovery, PDFium loader, vision transcription, Excel/CSV/R/text loaders, hash cache
│   ├── evidence/                    # Anchor models, verbatim/fuzzy quote matcher, EvidenceStore
│   ├── compiler/                    # SIR schema, context builder, claim extractor, methodology compiler, validator, blind re-check
│   ├── execution/                   # 19 deterministic operators, checked code lane, blind executor, trusted comparator, receipts, sandbox guard
│   ├── adjudication/                # Verdict bounding, uncertainty rules, errata resolution, facts, collection synthesis
│   └── linker/                      # Deterministic citation checks & batched LLM entailment firewall
├── tests/
│   ├── unit/                        # 625 unit tests (operators, comparator, validator, re-check, linker, providers, HTML)
│   ├── integration/                 # 22 end-to-end pipeline, concurrency, deadline, resume, & CLI tests (mock LLM)
│   ├── adversarial/                 # 14-case synthetic break matrix (test_break_matrix.py)
│   └── scientific/                  # 24 starter-collection regression tests (auto-skipped when data absent)
└── docs/
    ├── kaggle_writeup.md            # Full competition submission writeup
    ├── documented_failure.md        # Complete pre-fix / post-fix failure traces
    ├── citation_audit.md            # Independent 497-assertion / 905-anchor citation audit
    └── images/                      # Screenshots of report.html used in README
```

---

## Test Suite

No test ever calls a live model or the network — provider keys are stripped and `.env` is ignored during test execution.

```bash
uv run pytest                  # Full offline suite: 689 tests (24 starter regressions auto-skip without the data)
uv run pytest -m "not slow"    # Fast feedback subset
```

**Continuous integration** ([`ci.yml`](.github/workflows/ci.yml)) runs on every push, offline and with no key: the suite on Ubuntu, Windows and macOS with Python 3.12 and 3.13; a CLI smoke test that reviews three synthetic papers with `--no-llm` and validates every output; line coverage (91%, measured in-process); a licence audit that fails on any GPL-family or unknown licence; pip-audit on the locked dependencies; and gitleaks over the full git history.

| Suite | Tests | What It Verifies |
|---|---:|---|
| [`tests/unit/`](tests/unit) | **629** | Ingestion formats, all 19 operators, exact comparator bindings, compiler repairs & validator, blind re-check, verdict clamping, citation linker, HTML report builder, cache concurrency, and real OpenAI/Anthropic SDK portability against mock endpoints |
| [`tests/integration/`](tests/integration) | **22** | Full end-to-end pipeline with a fake LLM: parallel execution, per-paper failure isolation, deadline fallbacks, `--resume`, `--paper` filters, single-folder vs collection input, non-biomedical papers, and CLI exit codes |
| [`tests/adversarial/`](tests/adversarial/test_break_matrix.py) | **14** | **14-case synthetic break matrix:** wrong estimator, shifted spreadsheet coordinates, reversed groups, resolved vs active errata, censored values (`<0.10`), correct quote with wrong conclusion, hardcoded expected targets, summary-only data, similar topics without shared data, unrunnable code, **prompt injection inside paper text**, renamed folders, shuffled columns, and a clean control |
| [`tests/scientific/`](tests/scientific) | **24** | Starter-collection ingestion & operator regression checks (automatically skipped unless `REVIEWER_STARTER_COLLECTION` points to local starter data) |

---

## Design Trade-Offs and Limitations

### Key Design Choices

| Choice | Rationale |
|---|---|
| **Blind executor + single comparator** | Prevents test specifications from being bent toward a known printed target; enforces separation of test design, execution, and grading in code. |
| **19 built-in operators first; LLM-written scripts only to confirm** | Operators are deterministic, hashed on every receipt and independent of column naming quirks. Checked scripts reach values no operator can, but a script can misread the paper's method in ways no check catches, so it may verify a value and never refute one. |
| **Target-masked blind re-check** | Prevents confirmation-biased denominator hunting while catching genuine test misreadings before falsely accusing a paper. |
| **Deterministic firewall before 1 batched entailment call** | Free checks eliminate invented anchors, quotes, and numbers upfront; one cheap entailment call catches semantic leaps; failing assertions are stripped rather than printed. |
| **No tools / no web retrieval / no external downloads** | Guarantees Rule 5b compliance (zero risk of pulling external peer reviews, commentaries, or retraction notices) and full determinism from folder + model API alone. |
| **Strict MIT + zero AGPL/GPL stack** | Clean commercial-compatible licensing (`pypdfium2` over PyMuPDF), with zero paper-specific rules or regexes anywhere in `src/`. |

### Known Limitations

- **Supplied code is not executed:** Supplied code is never executed in this version; it is indexed as text for line citations.
- **Model-written scripts run on the host:** the checked code lane uses a restricted separate process (allowlist, audit hook, no keys, time limit), not a container. Docker is not used. A value verified by a model-written script rests on that script's reading of the method, which the report shows but nothing checks independently. Scripts are confirm-only, and a script's p-value never counts.
- **Evidence scope:** Errata checks read the paper and any corrections supplied in its input folder under Rule 5(a)(i). All evidence comes from that folder.
- **Chart-only numbers:** Figures are transcribed only on image-only pages; numbers shown exclusively inside charts on text pages are reported as missing information. Pages with a text layer are not sent to a vision model, so labels inside raster figures and plotted values are not read.
- **One-digit tolerance:** A value printed to one significant digit gets a one-unit allowance (a printed 0.02 accepts 0.01 to 0.03). Such a match is labelled "close to, but does not round to" the printed value, and the review lists it.
- **Operator coverage:** Complex statistical models outside the 19 built-in operators (e.g., mixed-effects or Cox/survival models) are checked via printed summary arithmetic where possible, otherwise marked `Cannot be assessed`.
- **Testability decided at extraction:** Testability is decided when claims are extracted, so a claim that a summary table could test may still be marked untestable. In the audited `claude-sonnet-5-5` run, a Mathys claim that pathology-associated cell subpopulations are enriched with female cells was left Cannot be assessed (as in each of four such runs), although, according to the audit, the FDR-corrected Fisher p-values of supplementary Table 5 would check it at summary level, and the same table shows an exception (Opc1 is male-enriched).
- **Interpretation errors:** Problem-finding misses interpretation errors that the numbers do not reveal. Meigs et al. describe the net reclassification improvement as having "appropriately reclassified 4.1% of the participants", but an NRI is the sum of two within-group net proportions (among cases and among non-cases), not a share of participants. The review verified the 4.1% value, correctly, but did not flag the wording.
- **LLM stochasticity & conservative bias:** Claim extraction varies between runs on the same papers, so verdicts can too: three `claude-sonnet-5-5` starter runs of the same code verified 21 of 27, 26 of 31 and 23 of 28 claims. Beyond that, a wrong test that happens to match numerically is not re-checked; and our conservative guards (unconfirmed double-failed corrections, non-contradicting guessed model codings, shared-factor escalations) intentionally prefer `Cannot be assessed` over false `Contradicted` verdicts.
- **Benchmark scope:** Every provider ran live end-to-end, while the 20-paper unseen PLOS batch ran on the development provider only, and the latest-code `claude-sonnet-5-5` run went through a CLI harness rather than an API key.

---

## Dependencies, Licenses, and Credits

This project is released under the [**MIT License**](LICENSE) (OSI-approved, no commercial-use restrictions). All package versions are pinned in `uv.lock`; **PyMuPDF and all AGPL/GPL packages are deliberately excluded.**

| Package | Version | License | Role |
|---|---|---|---|
| `openai` | `3.65.0` | Apache-2.0 | OpenAI, Gemini OpenAI-compatible, and custom OpenAI-compatible client |
| `anthropic` | `2.18.0` | Apache-2.0 | Native Anthropic Messages API client (streamed) |
| `pypdfium2` | `5.15.2` | BSD-3-Clause / Apache-2.0 | PDF text extraction, page health classification, and page rendering |
| `pdfplumber` | `0.11.11` | MIT | Single-page table extraction helper *(installed, not yet called by pipeline)* |
| `python-calamine` | `0.10.0` | MIT | Fast Excel workbook reading |
| `openpyxl` | `3.1.5` | MIT | Excel cell values and exact coordinate mapping |
| `xlrd` | `2.0.2` | BSD | Legacy `.xls` spreadsheet reading |
| `rdata` | `1.1.0` | MIT | R `.rda` / `.rds` data file loading |
| `pandas` | `3.1.2` | BSD-3-Clause | Tabular manipulation |
| `scipy` | `1.18.1` | BSD-3-Clause | Statistical hypothesis tests & distributions |
| `pydantic` | `2.14.4` | MIT | Strict data schemas, validation, and serialization |
| `pytest` *(dev)* | `9.2.0` | MIT | Offline test suite |

*Transitive dependencies include `numpy` (BSD-3-Clause), `pdfminer.six` (MIT), and `xarray` (Apache-2.0); environment managed with `uv`.*

### Models and Data

- **Models evaluated:** DeepSeek V4.1 Flash (Neuralwatt, development & 20-paper batch), OpenAI (`gpt-6.2-sol`, `gpt-6-luna`), Anthropic (`claude-sonnet-5-5`, `claude-haiku-5-5`), and Google (`gemini-4-hydrogen`). No model was trained or fine-tuned.
- **Data policy:** No competition papers or data are redistributed in this repository. `examples/multi_field_plos/` holds generated reviews of five CC BY PLOS ONE articles, with attributed excerpts and DOI links; corresponding-author email addresses are removed. All third-party papers retain their original licenses.

<details>
<summary><b>Click to view all 30 papers cited for development, regression testing, and generalization (5 starter + 25 open-access PLOS DOIs)</b></summary>

#### Starter Collection (5 papers — development & local regression tests only; not in repository)
- Meigs et al. (2008) — *Genotype Score in Addition to Common Risk Factors for Prediction of Type 2 Diabetes*
- Cohen et al. (2018) — *Detection and localization of surgically resectable cancers with a multi-analyte blood test (CancerSEEK)*
- Strittmatter et al. (1993) — *Apolipoprotein E: High-avidity binding to β-amyloid and increased frequency of type 4 allele in late-onset familial Alzheimer disease*
- Parsons et al. (2008) — *An Integrated Genomic Analysis of Human Glioblastoma Multiforme*
- Mathys et al. (2019) — *Single-cell transcriptomic analysis of Alzheimer's disease*

#### Generalization Collection (25 open-access PLOS papers, Creative Commons licenses; not in repository)
`10.1371/journal.pone.0354236` · `10.1371/journal.pone.0134616` · `10.1371/journal.pone.0131200` · `10.1371/journal.pone.0343055` · `10.1371/journal.pone.0278651` *(screenshots above)* · `10.1371/journal.pone.0222321` · `10.1371/journal.pone.0237515` · `10.1371/journal.pone.0346251` · `10.1371/journal.pone.0309689` · `10.1371/journal.pone.0253404` · `10.1371/journal.pbio.2002731` · `10.1371/journal.pone.0229130` · `10.1371/journal.pone.0146310` · `10.1371/journal.pone.0299196` · `10.1371/journal.pone.0245261` · `10.1371/journal.pone.0195907` · `10.1371/journal.pone.0251346` · `10.1371/journal.pone.0288548` · `10.1371/journal.pone.0326146` · `10.1371/journal.pone.0264695` · `10.1371/journal.pone.0288453` · `10.1371/journal.pone.0255597` · `10.1371/journal.pone.0161327` · `10.1371/journal.pone.0353469` · `10.1371/journal.pone.0234688`

</details>
