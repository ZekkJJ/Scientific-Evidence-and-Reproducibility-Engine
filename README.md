# Scientific Compiler: traceable review and reproduction of scientific papers

AI Robotix Hackathon entry. Point the system at a paper folder (or a collection of them). For each paper it extracts the main claims, turns the paper's methods into blind test specifications, recomputes the reported numbers from the supplied data and tables, and compares them with what the authors printed. It then writes a review dossier in which every finding cites an exact location: a PDF page, a spreadsheet cell, a CSV or code line, or an execution receipt. A final pass writes a short summary of the whole collection.

The model never grades its own work. Numbers are recomputed by deterministic Python operators and compared by a trusted comparator. The verdicts the language model may choose are bounded by what actually ran, and every assertion in the output must pass a citation linker that checks the cited file, the quote and every number before the assertion is printed.

<!-- TODO: add the Writeup and video links once published. -->

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 automatically; the project supports Python 3.12 and 3.13) and an API key from OpenAI, Anthropic or Google (Gemini). One key is enough: the provider is picked from whichever key is set (see [Configuration](#configuration)).

```powershell
# Windows PowerShell
git clone <this repository> reviewer; cd reviewer
uv sync
$env:OPENAI_API_KEY = '<your key>'   # or ANTHROPIC_API_KEY, or GEMINI_API_KEY
uv run review --input 'C:\path\to\paper_folder' --output 'C:\path\to\output'
```

```bash
# macOS / Linux
git clone <this repository> reviewer && cd reviewer
uv sync
export OPENAI_API_KEY='<your key>'    # or ANTHROPIC_API_KEY, or GEMINI_API_KEY
uv run review --input /path/to/paper_folder --output /path/to/output
```

`--input` accepts either:

- a **single paper folder** in the competition format (`paper.pdf`, `README.md`, and optionally `data/` and `supplements/`); it is reviewed as a one-paper collection named after the folder; or
- a **collection** directory with one such folder per paper.

Instead of exporting the key you can put it (for example `OPENAI_API_KEY=...`) in a `.env` file in the directory you run the command from (see `.env.example`). Variables already set in the shell take precedence over `.env`.

Optional: `uv sync --compile-bytecode` once after installing makes later start-ups faster (pandas and xarray otherwise compile on first import).

### Command-line options

| Option | Default | Meaning |
|---|---|---|
| `--input DIR` | required | A paper folder or a collection of paper folders |
| `--output DIR` | required | Where dossiers, the collection summary and the run report are written |
| `--paper TEXT` | all papers | Only review papers whose folder name contains `TEXT` (repeatable) |
| `--workers N` | 5 | Papers reviewed in parallel |
| `--resume` | off | Reuse the evidence index and the compiled-claims checkpoints of a previous run in the same output directory |
| `--no-llm` | off | Deterministic run with no model calls: claims are quoted from the paper but not tested |
| `--deadline SECONDS` | 1200 per wave of `--workers` papers, at least 2400 | After this, papers still running get a fallback dossier so no paper is left without a review |

The command exits with status 0 when every paper has a valid dossier, 1 if any output is missing, and 2 if `--input` does not exist. It prints one summary line, for example: `5 dossiers (5 full, 0 deterministic, 0 minimal) in … s; tokens … in / … out; cost $…; missing outputs 0`.

## Outputs

```
<output>/
  dossiers/<paper_id>.json   one dossier per paper (machine-readable, validated schema)
  dossiers/<paper_id>.md     the same dossier, rendered for reading
  collection_summary.json    conflicting findings, shared data, shared topics, further evidence needed
  collection_summary.md
  run_report.json            models, per-stage and per-paper time, tokens, estimated cost, errors
  _artifacts/                evidence index, parsed-table cache and per-paper checkpoints
                             (work/<paper_id>/compiled.json, execution/, dossier.json)
```

Each dossier has the sections the competition asks for: summary (at most 150 words), numbered main claims, an evidence check with one verdict per claim, a data-and-code check (verified / failed / could not be run), reporting gaps (documented problems kept separate from missing information), questions for the authors, and a recommendation (Accept / Minor revision / Major revision / Reject) with a confidence level. Every assertion carries `evidence_ids` and, where it cites a page, a verbatim `quote`.

`run_report.json` contains, among other things:

- `models`: the provider, preferred model and endpoint for each role; `llm_usage` lists the models that actually answered, with their calls and tokens;
- `stage_seconds` (ingest, collection) and, under `papers.<paper_id>`, each paper's `stage_seconds`, `seconds`, `llm_calls`, tokens and `estimated_usd`;
- `per_paper`: `wall_seconds_per_paper` (whole run divided by papers), `mean_paper_seconds`, `max_paper_seconds`, `estimated_usd_per_paper`, `max_paper_usd`;
- `dossier_paths`: `full`, `deterministic` (LLM adjudication failed; built from the checks alone) or `minimal` (nothing could be compiled);
- `errors`, `paper_errors` and `missing_outputs`.

## Configuration

Set one provider key; nothing else is needed. The provider is picked from whichever key is set:

| Key variable | Provider | Default model (fallbacks in order) | API | Listed price, USD per 1M tokens in / out |
|---|---|---|---|---|
| `OPENAI_API_KEY` | OpenAI | `gpt-6.2-sol` (`gpt-6.1-terra`, `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.1`) | Chat Completions, `openai` SDK | $2 / $10 |
| `ANTHROPIC_API_KEY` | Anthropic | `claude-sonnet-5-5` (`claude-sonnet-5`, `claude-haiku-5-5`) | Messages API, `anthropic` SDK, streamed | $2 / $10 |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Google | `gemini-4-hydrogen` (`gemini-3.8-flash`, `gemini-flash-latest`) | Gemini's OpenAI-compatible endpoint | $1.50 / $7.50 |
| `NEURALWATT_API_KEY` | Neuralwatt (used in development) | `deepseek-v4.1-flash` | OpenAI-compatible | $0.15 / $0.60 |

With several keys set, the first in this table is used; `REVIEWER_LLM_PROVIDER` picks another. Prices are the providers' listed prices on 2026-12-07 and are used only for the cost estimate in `run_report.json`.

**The model is chosen at run time.** Model names change faster than code: OpenAI's gpt-5 family shuts down on 2026-12-11 and gemini-2.5 shut down on 2026-12-01. At the first call of a run, the client lists the models the key can use (one request, no tokens) and takes the first default model on that list. If none is listed, it takes the newest listed release of the same family (a later `gpt-*-sol`, `claude-sonnet-*`, `gemini-*-hydrogen` or `gemini-*-flash`). If listing fails, it tries the defaults in order. A call refused because the model does not exist or the key may not use it moves to the next model, and the whole run remembers that. `REVIEWER_LLM_MODEL` switches all of this off and uses the model you name. The model that actually answered each call is recorded in `run_report.json`.

**Reasoning effort per call.** Claim extraction and the blind re-check design the tests that everything downstream depends on, so they run at `medium` effort. Adjudication, the entailment check, citation repair, vision and the collection summary run at `low`. If reasoning uses up the output budget (an empty reply, or JSON cut off mid-object), the call is retried at once at the provider's lowest effort (`low` on OpenAI and Anthropic, `minimal` on Gemini), and later calls of that kind start there.

**Each provider gets only the parameters it accepts.** OpenAI: `max_completion_tokens`, JSON mode, no temperature (its reasoning models accept only the default). Anthropic: the native Messages API, streamed, with `output_config.effort`, the system prompt marked for prompt caching, and no sampling parameters. Gemini: `max_tokens`, with JSON requested in the prompt rather than through JSON mode, and no temperature (the compatible endpoint documents neither). If an endpoint still rejects a parameter (HTTP 400 or 422 naming it), the client drops or adapts it, retries, and remembers it for the rest of the run: it sends `max_completion_tokens` instead of `max_tokens`, or lowers the budget to the limit the error states, or stops sending the parameter. Each adaptation is logged as a failed call in `run_report.json`. Any other error is raised unchanged. Rate limits (HTTP 429), timeouts and server errors are retried by the SDK up to 6 times, honouring `Retry-After`.

Optional overrides:

| Variable | Default | Purpose |
|---|---|---|
| `REVIEWER_LLM_PROVIDER` | detected from the keys | `openai`, `anthropic`, `gemini` or `neuralwatt` |
| `REVIEWER_LLM_MODEL` | chosen at run time (above) | Use this model ID and no other |
| `REVIEWER_LLM_API_KEY` | none | The key itself; its format (`sk-ant-`, `AIza`, `sk-`) tells the provider |
| `REVIEWER_LLM_API_KEY_ENV` | the provider's own variable | Name of another variable that holds the key |
| `REVIEWER_LLM_BASE_URL` | the provider's endpoint | Any other OpenAI-compatible chat-completions endpoint (needs `REVIEWER_LLM_MODEL` and a key) |
| `REVIEWER_LLM_REASONING_EFFORT` | `medium` for claim extraction and the re-check, `low` otherwise | One effort level for every call |
| `REVIEWER_LLM_MAX_TOKENS` | `64000` | Output ceiling per call, reasoning included (only tokens used are billed) |
| `REVIEWER_LLM_PRICE_INPUT_PER_MTOK` / `_OUTPUT_PER_MTOK` | the model's listed price | USD per million tokens, for the cost estimate |
| `REVIEWER_LLM_DISCOVER` | `1` | `0` skips the model listing and tries the defaults in order |
| `VISION_*` (same suffixes) | the main provider and model, 16000 tokens | Model used to transcribe image-only PDF pages |

Any other OpenAI-compatible server (a local model, a gateway) works too:

```bash
export REVIEWER_LLM_BASE_URL=http://localhost:8000/v1
export REVIEWER_LLM_MODEL=<model id>
export REVIEWER_LLM_API_KEY=<key>
```

On PowerShell, use `$env:NAME = 'value'` instead of `export`. Such an endpoint gets standard parameters only, adapted as above when it refuses one. Its cost appears as `null` unless the two price variables are set; it is never guessed. For `VISION_*`, use a model that accepts images, or image-only pages are reported as unreadable.

Tests: `tests/unit/test_providers.py` (provider detection, model listing and fallback, and the real OpenAI and Anthropic SDKs against mock endpoints, checking each provider's request) and `tests/unit/test_llm_portability.py` (an endpoint that refuses each parameter in turn). No test needs a key or the network.

No call ever declares a tool, so the model has no web search or external retrieval: the evidence is only what the system puts in the prompt, taken from the paper's own folder.

## How it works

The pipeline is a seven-pass "scientific compiler", with a blind re-check between the comparator and the adjudicator. Steps 2 to 7 run per paper, in parallel across papers.

1. **Ingestion and evidence index.** Discovers each paper's files without knowing any paper by name and indexes them as citable *anchors*. PDFs are read with pypdfium2. Each page gets a health class (`text`, `ocr_layer`, `garbled`, `raster_only`, `low_text`); image-only pages are sent to the vision model for transcription (up to 12 per paper) or, without one, listed as unreadable rather than guessed. Spreadsheets are read with python-calamine, openpyxl and xlrd (keeping cell coordinates even when tables start below empty rows), CSVs line by line, R data files (`.rda`, `.rds`) with rdata, and text, README and code files line by line. Large workbooks and R files are parsed in a separate process and cached.
2. **Methodology compiler.** One LLM call (plus at most one repair call) reads the paper text and a manifest of the supplied tables and returns: the main claims, each with a verbatim quote; the numbers the paper reports; and **blind test specifications** that say how to recompute each number from the supplied data or from other printed numbers. A validator rejects any test that contains the value it is meant to recompute, cites a file or column that does not exist, or leaves out required settings such as how to treat censored values (`<0.10`). Claims whose quote cannot be found in the files are dropped. The compiler also records errata notices and methodological concerns, only when their quotes can be located.
3. **Blind executor.** Runs each test with trusted built-in operators (`execution/operators.py`): cohort counts, grouped rates and aggregates, log2 fold changes, binomial standard errors and tests, contingency tests, two-group, paired and k-group tests (t, Mann-Whitney, Wilcoxon, ANOVA, Kruskal-Wallis), correlations, linear regression (coefficient, standard error, t, p, R²), quantiles and IQR, classification metrics (accuracy, precision, recall, F1), sums, sign consistency, value lookups and arithmetic formulas. The executor never sees the reported value. Each run produces an `ExecutionReceipt` (run ID, input anchors, parameters, operator code hash, status, computed value). **Supplied code is not executed in this version**: it is indexed for file:line citation and reported under "could not be run" (`isolation_unavailable` when Docker is absent; execution in a locked-down Docker container is prepared but not enabled).
4. **Trusted comparator.** The only component that sees both the computed and the reported value. It applies the printed precision (`73%` matches 72.9%; `4.6 × 10⁻⁵` matches 4.62e-5), bounds (`P < 10⁻⁹⁶`), sign and ratio inversions (`direction_reversed`) and alternative estimators the paper's methods leave open (`compatible_under_assumption`). One recomputed number can equal at most one of several different printed numbers: when a test that returns one number is bound to printed numbers that differ from each other (a stage-II median bound to the stage-I, II and III figures, or a total bound to each of its parts), the extra bindings are marked `unassessable` ("ambiguous binding"), never counted as mismatches.
5. **Blind re-check of failed tests.** A failed comparison may mean the paper is wrong, or that the test misread the paper. One LLM call per paper (only when a test failed, or returned one number for several different printed numbers and matched none) audits each such test **without seeing the printed value**: it gets the original test, the paper's method excerpts, the input table schemas (row counts, title and footnote rows) and the blind receipt, with every printed form of the target replaced by `[masked]`. It answers `method_correct` (the contradiction stands), `revise_sir` (it names the defect and gives one corrected test, which goes through the same validator, executor and comparator; the original comparison is withdrawn and both receipts are shown; a corrected test that matches counts, one that fails too leaves the value unchecked, since no re-check confirmed it) or `schema_insufficient` (the comparison is withdrawn; that part of the claim becomes "Cannot be assessed"). See [docs/documented_failure.md](docs/documented_failure.md).
6. **Adjudicator.** Derives each claim's `verification_scope` from what actually ran: `raw_reproduction` (observation-level data recomputed), `summary_arithmetic` (printed summaries recomputed), `static_inspection` (tests or code exist but nothing could be compared) or `unassessable`. Errata are resolved against the supplied files (already applied, or still active). One LLM call then writes the dossier, choosing each verdict only from the verdicts the checks allow (see below). The recommendation and confidence are bounded the same way. If this call fails, a deterministic dossier is built from the checks alone.
7. **Assertion-level citation linker.** Every assertion is checked deterministically. The cited evidence must exist and belong to the paper. Computed claims must cite a receipt whose input anchors exist. Quotes must appear in the cited page or cell; matching is strict on clean text and fuzzy only on OCR or vision-transcribed pages. Every number must be printed in the cited evidence or produced by a cited receipt. Assertions that pass then go through **one** batched LLM entailment check per dossier (catching "correct quote, wrong conclusion"), one repair attempt, and anything still failing is removed. A verdict left without support is downgraded to "Cannot be assessed".
8. **Collection synthesizer.** One LLM call writes the collection summary from the dossiers, then the same linker checks it. "Shared data" is only allowed for papers with a detected signal (an identical data file, a common dataset accession or a named cohort); similar topics are reported separately as shared topics. A conflicting finding must cite evidence from at least two papers.

### Citations

Evidence IDs are anchors of the form `<paper_id>:<path>[:<locator>]`:

| Example | Points to |
|---|---|
| `paper_x:paper.pdf:p4` | page 4 of the paper |
| `paper_x:paper.pdf:p4:vision` | vision transcription of page 4 |
| `paper_x:data/results.xlsx:Sheet1!D12` | one spreadsheet cell |
| `paper_x:data/counts.csv:L3-L3` | one CSV line |
| `paper_x:code/analysis.R:L10-L25` | lines of a code file |
| `paper_x:data/objects.rda:<object>` | an object in an R data file |
| `R-paper_x-T003-<hash>` | the execution receipt of test T003 |

### Verdicts

Each claim gets one of the competition's labels, **Verified**, **Contradicted** or **Cannot be assessed**. The checks bound which one the model may choose:

| What the checks found | Allowed verdicts (default first) |
|---|---|
| The evidence cannot test the claim (`unassessable`) | Cannot be assessed |
| Tests or code exist but nothing could be compared (`static_inspection`) | Cannot be assessed |
| Every compared number matches | Verified |
| A number is reproduced only under an alternative estimator the methods leave open | Verified, Contradicted |
| A mismatch or reversed direction, while other parts of the claim match | Contradicted, Verified |
| Only mismatches, or an erratum the supplied files still do not reflect | Contradicted |
| A failed test the blind re-check withdrew, with no corrected test that ran or a corrected test that fails too, while other parts match | Cannot be assessed, Verified |
| A count of a supplied table's records that differs from a total printed in the text, while other parts match | Cannot be assessed, Verified |

A recomputed number always rules out "Cannot be assessed": checking only summary tables still counts as evidence, and the missing raw data are listed under missing information. Code that could not be run is a limitation of the review, never evidence against a claim, and so is a failed test that the blind re-check found to have misread the paper; when its corrected test reproduces the printed value, that match counts instead, and when the corrected test fails too, the value is left unchecked (a second reading that no re-check confirmed is not evidence of an error in the paper). Values an erratum marks as superseded never count as contradictions. A count of a supplied table's rows that differs from a total printed in the text is reported as a coverage gap, not a contradiction: the file may list only part of the population, for example only the patients with a detected mutation (see the documented failure).

## Reliability

- **Per-paper isolation.** Each paper runs in its own worker with its own LLM client and checkpoints. A paper that fails gets a fallback dossier (deterministic if its claims were compiled, minimal otherwise), so a failure in one paper never removes another paper's review.
- **Deadline.** Papers still running after `--deadline` seconds get fallback dossiers, and the run exits instead of hanging on a stuck network call.
- **Resume.** `--resume` reuses the evidence index and compiled checkpoints in the output directory.
- **Shared data files.** Papers that ship the same data file share one parsed-table cache entry, keyed by the file's hash. Every write goes to its own temporary file and is renamed into place, with a short retry when Windows reports the file busy, so parallel ingestion never loses a table. (An earlier version lost one: two writers shared a temporary name.)
- **Output check.** Before exiting, the supervisor verifies that every discovered paper has valid JSON and Markdown output.
- **Model replies.** Invalid JSON is re-requested once with the validation error. A reply that is empty or cut off mid-JSON because reasoning used the token budget is retried at once at the provider's lowest reasoning effort, and later calls of the same kind skip reasoning from the start.
- **Provider differences.** A request rejected because of a parameter the endpoint does not accept is adapted and retried, and a model the key cannot use is replaced by the next one (see [Configuration](#configuration)).
- **Re-check.** If the re-check call fails, the original comparisons stand unchanged.

## Run details

Measured on the five starter papers with the development provider, because that is the key we had. Judges' runs will use their own provider (see [Configuration](#configuration)); `run_report.json` records the time, tokens and estimated cost of every run, per paper.

| | |
|---|---|
| Language model | `deepseek-v4.1-flash` (DeepSeek V4.1 Flash), `reasoning_effort=low` (the re-check runs without reasoning on this model: see `src/reviewer/llm.py`) |
| Provider | Neuralwatt, OpenAI-compatible API (`https://api.neuralwatt.com/v1`) |
| Vision | the same model, only for image-only PDF pages |
| Listed price | $0.15 per million input tokens, $0.60 per million output tokens (reasoning tokens bill as output). The estimate uses the listed price, an upper bound: the provider caps energy-billed requests at it. |
| LLM calls per paper | compile (+ at most 1 repair), 1 re-check only when a test failed, adjudicate, 1 entailment check, at most 1 citation repair; plus 1 collection call and its entailment check per run; plus vision calls for image-only pages. 33 calls in the run below, 1 of them a compile reply cut off by reasoning and retried at once. |
| Time per paper | 59 s of wall-clock time per paper (cold start, 5 papers in parallel: 296 s for the run, including 31 s of ingestion and 37 s for the collection summary). Each paper's own pipeline took 147–218 s (mean 177 s), most of it waiting on the model. |
| Cost per paper | $0.044 per paper on average, at most $0.053 ($0.22 for all 5 papers plus the collection summary: 421,279 input and 257,201 output tokens). |
| Other providers | Not measured. At the same token counts, the listed prices would give about $0.68 per paper with `gpt-6.2-sol` or `claude-sonnet-5-5` and $0.51 with `gemini-4-hydrogen`; the real figure depends on how many reasoning tokens each model spends. |
| Machine used | Windows 11 laptop, AMD Ryzen 7 8845HS (8 cores), 15 GB RAM, Python 3.12; measured on 2026-12-07 |

## Documented failure

**False contradictions from tests that misread the paper** (full traces: [docs/documented_failure.md](docs/documented_failure.md)). In the first live run, the compiler wrote tests that misread the data in three papers, and the claims came out **Contradicted** although the paper's numbers are right:

- **Parsons, claim 8.** The CDKN2A deletion rate was computed on a table that lists only altered samples, giving 11/11 = 100% against the printed 50%. The right denominator is the 22 samples named in a table footnote.
- **Meigs, claim 6.** Two net reclassification improvements left out cells of the reclassification table, giving −0.907 and 1.328 against the printed 2.60% and 2.13%.
- **Cohen, claim 8.** A filter kept healthy controls among the patients, giving 1617 against the printed 805.

Every one of these tests had passed the validator. The comparator was right that the numbers differed; the tests themselves were wrong.

*Fix:* a **blind re-check** of every failed test (step 5 of "How it works"), which never sees the printed value, plus a validator rule that rejects formula inputs that are declared but never used. In the live re-run, the re-check named the defect and corrected all four misread tests. Each corrected test reproduced the printed value exactly: 0.5, 2.598, 2.130 and 805. The three claims moved from Contradicted to Verified, and the reviews show both receipts. A fifth failed test (Parsons, claim 6: 1.441 against 1.51) was confirmed as following the paper's method, so that contradiction stands. None of the re-check prompts contained a target value.

**An earlier failure: a unit slip (Meigs et al., 2008).** In an early live run, one claim reported a share of participants as a percentage. The compiler wrote a correct test, but it left the test's output scale as `raw` instead of `proportion`. The test returned the fraction 0.0408, and the comparator compared it literally with the printed 4.1. It reported a **mismatch**, which would have led to a "Contradicted" verdict for a claim the data actually support (0.0408 is 4.08%, which prints as 4.1%).

*Why it happened:* the operators return proportions, and the compiler must declare the scale of each test. The comparator trusted that declaration, and the language model occasionally omits it.

*Fix:* when a test on the `raw` scale returns a value between −1 and 1, the printed value is a percentage and the literal comparison fails, the comparator now also tries the proportion reading. A match found this way is labelled in the comparison note ("read as a proportion of the printed percent"). The literal reading always wins when it matches, and a genuinely different number still fails (unit tests in `tests/unit/test_execution.py`).

## Tests

```bash
uv run pytest            # the full suite (515 tests, all passing on a fresh clone, 2026-12-07)
uv run pytest -m "not slow"
```

The suites are:

- `tests/unit`: ingestion, operators, comparator, compiler validation, the blind re-check, adjudication, linker, provider detection and portability (mock endpoints for OpenAI, Anthropic and Gemini), cache concurrency;
- `tests/integration`: the end-to-end pipeline with a fake language model, including concurrency, failure isolation, the deadline, resume, the paper filter, single-folder input and the CLI;
- `tests/adversarial`: a 14-case break matrix, including the wrong estimator, shifted spreadsheet coordinates, reversed groups, resolved versus active errata, censored values, correct quote with wrong conclusion, hardcoded expected results, summary-only data, similar topics without shared data, unrunnable code, prompt injection inside the paper, renamed folders, shuffled columns and a clean control;
- `tests/scientific`: regression checks on the starter collection, skipped unless it is available (set `REVIEWER_STARTER_COLLECTION` to its path).

No test calls a real model: provider keys are removed and `.env` is not loaded during tests.

## Dependencies and licenses

| Package | Version | License | Used for |
|---|---|---|---|
| openai | 3.65.0 | Apache-2.0 | client for OpenAI, Gemini's OpenAI-compatible endpoint and other compatible servers |
| anthropic | 2.18.0 | Apache-2.0 | client for Anthropic's Messages API |
| pypdfium2 | 5.15.2 | BSD-3-Clause / Apache-2.0 (PDFium) | PDF text, page health, page rendering |
| pdfplumber | 0.11.11 | MIT | single-page table extraction helper (installed, not yet called by the pipeline) |
| python-calamine | 0.10.0 | MIT | fast Excel reading |
| openpyxl | 3.1.5 | MIT | Excel cells and coordinates |
| xlrd | 2.0.2 | BSD | legacy `.xls` files |
| rdata | 1.1.0 | MIT | R `.rda` / `.rds` files |
| pandas | 3.1.2 | BSD-3-Clause | tables |
| scipy | 1.18.1 | BSD-3-Clause | statistical tests |
| pydantic | 2.14.4 | MIT | schemas and validation |
| pytest (dev) | 9.2.0 | MIT | tests |

Transitive dependencies include numpy (BSD-3-Clause), pdfminer.six (MIT) and xarray (Apache-2.0); exact versions are pinned in `uv.lock`. PyMuPDF and other AGPL or GPL packages are deliberately not used.

This project's own license: [MIT](LICENSE), an OSI-approved license that places no limit on commercial use. The papers, data and code in the competition collection keep their own licenses and are not part of this repository.

## Limitations

- Supplied code is indexed and cited but not executed.
- Figures are not read as images unless a PDF page is image-only. Numbers that appear only inside a chart cannot be recomputed and are reported as missing information.
- Reproduction is limited to the built-in operators (now including linear regression, quantiles, classification metrics, paired and k-group tests). Analyses they cannot express (for example, logistic regression, mixed or survival models) are checked through the paper's own printed numbers where possible, otherwise marked "Cannot be assessed".
- Public datasets that a paper cites (allowed by the rules) are not downloaded; only the supplied folder is used as evidence.
- Only the Neuralwatt profile has run live end to end; the OpenAI, Anthropic and Gemini profiles are tested against mock endpoints that check every request the SDKs send. Model listing, fallback and parameter adaptation exist so that a judge's key works even when a default model is missing or refuses a parameter.
- The language model decides which claims are "main" and how to test them. The validator and linker catch invalid tests and unsupported statements, and the blind re-check audits every failed test. A test that answers the wrong question but happens to *match* is not re-checked, and the re-check itself is a model's judgement (see the documented failure).
- Claim extraction varies between runs: two runs on the same paper can pick different main claims and tests, so verdicts for a paper can differ between runs. The verdict rules are built to stay conservative whatever the compiler produces (a mismatch only counts when the test's binding is unambiguous, the test was not itself a re-check's unconfirmed correction, and it is not merely a count of a file's rows).
