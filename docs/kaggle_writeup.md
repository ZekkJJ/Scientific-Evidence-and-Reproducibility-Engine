# Scientific Compiler

### Traceable Peer Review and Deterministic Reproduction of Scientific Papers

*The AI that designs a check never gets to declare it passed.*

[![Python 3.12 | 3.13](https://img.shields.io/badge/Python-3.12%20%7C%203.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2EA44F?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/LICENSE)
[![AGPL / GPL: none](https://img.shields.io/badge/AGPL%20%2F%20GPL-None-16A34A?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/pyproject.toml)
[![Managed by uv](https://img.shields.io/badge/Managed%20by-uv-DE5FE9?style=for-the-badge&logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Operators: 19 deterministic](https://img.shields.io/badge/Operators-19%20Deterministic-0EA5E9?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/operators.py)
[![CI: 3 OS x 2 Python](https://img.shields.io/github/actions/workflow/status/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/ci.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/actions/workflows/ci.yml)
[![Coverage: 91%](https://img.shields.io/badge/Coverage-91%25-22C55E?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/actions/workflows/ci.yml)
[![Licence audit: no GPL](https://img.shields.io/badge/Licence%20Audit-No%20GPL-22C55E?style=for-the-badge)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/actions/workflows/ci.yml)
[![Offline tests: 689 passing](https://img.shields.io/badge/Offline%20Tests-689%20Passing-22C55E?style=for-the-badge&logo=pytest&logoColor=white)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/tree/main/tests)

[![OpenAI gpt-6.2-sol](https://img.shields.io/badge/OpenAI-gpt--6.2--sol-10A37F?style=flat-square)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine#providers-and-configuration)
[![Anthropic claude-sonnet-5-5](https://img.shields.io/badge/Anthropic-claude--sonnet--5--5-D97757?style=flat-square&logo=anthropic&logoColor=white)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine#providers-and-configuration)
[![Google gemini-4-hydrogen](https://img.shields.io/badge/Google-gemini--4--hydrogen-4285F4?style=flat-square&logo=googlegemini&logoColor=white)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine#providers-and-configuration)
[![Demo video 3:24](https://img.shields.io/badge/Demo%20Video-3%3A24%20Walkthrough-FF0000?style=flat-square&logo=youtube&logoColor=white)](https://youtu.be/calQoshfSi8)
[![GitHub ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine](https://img.shields.io/badge/GitHub-ZekkJJ%2FScientific--Evidence--and--Reproducibility--Engine-181717?style=flat-square&logo=github&logoColor=white)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine)
[![Citation audit: 0 fabricated](https://img.shields.io/badge/Citation%20Audit-0%20Fabricated-22C55E?style=flat-square)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/docs/citation_audit.md)
[![AI Robotix Hackathon 2026](https://img.shields.io/badge/AI%20Robotix%20Hackathon-2026-6366F1?style=flat-square)](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine)

**[GitHub repository](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine)** · **[Video walkthrough (3:24)](https://youtu.be/calQoshfSi8)** · **[Documented failure, full traces](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/docs/documented_failure.md)** · **[Citation audit](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/docs/citation_audit.md)**

---

## At a Glance

Scientific Compiler reviews one paper folder, or a whole collection, from a single command. For each paper it extracts the main claims, recomputes the printed numbers from the authors' own data and tables, and writes a review dossier in which every finding points to a page, a table cell, a code line or a saved computation receipt. Each claim gets one of three verdicts:

![Verified](https://img.shields.io/badge/Verified-22C55E?style=flat-square) ![Contradicted](https://img.shields.io/badge/Contradicted-DC2626?style=flat-square) ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square)

| Metric | Measured result |
|---|---|
| **Input** | One paper folder or a collection of them, one command: `uv run review --input <dir> --output <dir>` |
| **Papers run end to end** | **30**: the 5 starter papers, a 5-paper multi-field PLOS collection and 20 more open-access PLOS papers |
| **Wall time per paper** *(5 in parallel)* | **60–78 s** development model (snapshot 19) · **44 s** `claude-sonnet-5-5` (latest code) · on snapshot 4: **14–32 s** `claude-sonnet-5-5`, **68–100 s** `gpt-6.2-sol` |
| **Cost per paper** | **\$0.053–0.063** development model · **\$0.50** `claude-sonnet-5-5` (latest code, estimated) · on snapshot 4: **\$0.24–0.33** `claude-sonnet-5-5` and `gpt-6.2-sol`, **\$0.011** `gpt-6-luna` |
| **Recomputation** | **19 deterministic operators**, plus up to 8 checked scripts per paper that can confirm a value but never refute one; supplied code is never executed |
| **False contradictions** | **0** in the latest runs (development model, snapshot 19; `claude-sonnet-5-5`, latest code), each verdict audited against the files |
| **Citations** | **0 fabricated, 0 unresolved** among 905 anchors behind 497 assertions, in a separate audit |
| **Tests** | **689**, offline; 665 pass on a fresh clone, and 24 starter regressions run when the local collection is present |
| **License** | **MIT**, with no AGPL or GPL dependency |

How a paper is reviewed, in four lines:

1. **The model never grades its own work.** A language model turns each claim into test specifications. Nineteen built-in Python operators run them without ever seeing the printed number. For a value no operator can test, the model may write a short checked script, whose result can confirm a printed value but never refute it.
2. **One comparator decides** whether the computed and printed values agree, and a second, blind model call audits every failed test before it can count against the paper.
3. **Verdicts are bounded by what ran.** No Verified without a matching check that carries the claim. No Contradicted without a failed check of a number the claim states, computed by a procedure the paper fixes. When the files cannot settle a claim, the answer is Cannot be assessed, and the dossier lists what is missing.
4. **Nothing unverified is printed.** Every sentence must pass deterministic anchor, quote and number checks, then an entailment check. In one five-paper run, 316 statements were checked and 40 failed: 24 were cut and 16 replaced with text from the sources.

---

## The Idea

Ask a language model whether a paper's data support a claim and you get a fluent answer that no one can check, from a system that can talk itself into agreeing. Scientific Compiler treats a paper the way a compiler treats a program. The model only writes tests. Deterministic code runs them. One trusted component compares the result with the paper. The model then writes the review, limited to the verdicts the checks allow.

> **Every guarantee below is enforced in Python code, not requested in a prompt.**

| Code-enforced guarantee | Where (under `src/reviewer/`) |
|---|---|
| **Blind execution.** The code that recomputes a number never sees the printed value; a test that contains its target is rejected | [`execution/executor.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/executor.py), [`compiler/validation.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/compiler/validation.py) |
| **One comparison boundary.** Computed and printed values meet in one place only | [`execution/comparator.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/comparator.py) |
| **Confirm-only scripts.** A model-written script that contains its target is rejected; its result can verify a printed value but never count against one, and its p-value never counts either way | [`execution/checked_code.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/checked_code.py), [`execution/comparator.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/comparator.py) |
| **Masked re-check.** A failed check is audited, with every printed form of the target masked, before it counts | [`compiler/recheck.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/compiler/recheck.py) |
| **Bounded verdicts.** A verdict outside what the checks allow is replaced by the deterministic default | [`adjudication/uncertainty.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/adjudication/uncertainty.py) |
| **Citation firewall.** An assertion that fails the citation checks is removed, never printed | [`linker/citations.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/linker/citations.py), [`linker/grounding.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/linker/grounding.py) |
| **Openable provenance.** Each run writes an offline `report.html` in which every citation and receipt opens | [`report_html.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/report_html.py) |
| **Isolation.** No supplied code runs; model-written scripts run only in a separate, locked-down Python process with no keys; no model call can search the web | [`execution/sandbox.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/sandbox.py), [`execution/checked_code.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/execution/checked_code.py), [`llm.py`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/src/reviewer/llm.py) |

---

## What a Run Produces

One command writes, per paper, a dossier as JSON and Markdown (summary, main claims with verbatim quotes, evidence check, data and code check, reporting gaps, questions for the authors, recommendation), plus a collection summary, `run_report.json` (models, time, tokens and cost per paper) and `report.html`, a self-contained page that loads nothing from the network.

The [five open-access example dossiers and run log](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/tree/main/examples/multi_field_plos) come from snapshot 19. Open the included `report.html` locally to inspect the sources and receipts.

> The four screenshots are of `report.html`, rendered from saved runs (screenshots 2 to 4 from an earlier snapshot). Paper text comes from an open-access paper: Iwasaki et al. (2022), PLOS ONE, CC BY, doi 10.1371/journal.pone.0278651.

![Run overview](https://raw.githubusercontent.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/main/docs/images/report_1_overview.png)

**1. Run overview.** Starter collection, development model, snapshot 19: 5 papers in 299 s for \$0.26, 18 Verified, 0 Contradicted, 21 Cannot be assessed, 413 statements citation-checked. Below: each paper's verdicts, recommendation, time and cost.

![A Verified claim](https://raw.githubusercontent.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/main/docs/images/report_2_claim.png)

**2. A claim Verified by raw-data reproduction.** One claim from a paper on 110 m hurdles. Five tests recomputed the sample size, mean, standard deviation and both range ends from the supplied observations. Each line cites its receipt and the page that prints the value.

![A citation opened onto the page](https://raw.githubusercontent.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/main/docs/images/report_3_citation.png)

**3. A citation, opened.** The page text with the quoted passage highlighted. The two garbled characters come from the PDF's own text layer.

![A recomputation receipt](https://raw.githubusercontent.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/main/docs/images/report_4_receipt.png)

**4. A receipt, opened (dark mode).** The test, the input file, the recomputed value (13.6528), the operator's code hash, the comparison with the printed 13.65 and the full receipt. Dark mode follows the system setting.

---

## Where Each Criterion Is Addressed

| Criterion | Points | Where in this Writeup |
|---|---|---|
| **Review quality** | 30 | *How It Works*, steps 2 to 6; *Results*, including real discrepancies found in papers from other fields |
| **Traceability** | 25 | Step 7; the screenshots above; *A Separate Check of the Citations* |
| **Judgment under uncertainty** | 10 | Step 6 and its verdict table; *Guards Against Our Own Errors*; the Strittmatter example |
| **Speed** and **Cost** | 10 + 10 | *Speed and Cost per Paper* |
| **Reproducibility** | 10 | *Running It*: one command, any paper folder, 689 tests that need no key, CI on 3 operating systems and 2 Python versions |
| **Writeup clarity** | 5 | *Design Choices and Why*; *Documented Failure* |

---

## How It Works

```
paper folder(s): paper.pdf, README.md, data/, supplements/
     |
 1  Evidence index                pages, cells, CSV and code lines -> citable anchors
 2  Methodology compiler (LLM)    claims + verbatim quotes, printed values, blind tests
     |  validator rejects leaked targets, unknown anchors, columns or levels
     +------------ printed values -----------------------------+
 3  Blind executor                19 built-in operators -> receipts |
     |  never sees printed values, never assigns verdicts       |
 4  Trusted comparator  <---------------------------------------+
 5  Blind re-check (LLM)          audits each failed test, target [masked]
 6  Adjudicator (LLM, bounded)    verdict only from what the checks allow
 7  Citation firewall             anchor, quote and number checks, then 1 entailment call
 8  Collection summary (LLM)      checked by the same firewall
     |
 dossiers/, collection_summary, run_report.json, report.html
```

> Steps 2 to 7 run per paper, in parallel across papers. Every paper is isolated: a failure degrades only that paper.

**1. Evidence index.** Files are found without knowing any paper by name. Every page, spreadsheet cell, CSV line and code line becomes a citable anchor, such as `paper_x:data/results.xlsx:Sheet1!D12` or `paper_x:code/analysis.R:L10-L25`. PDFs are read with pypdfium2. Image-only pages are transcribed by the vision model (up to 12 per paper) or listed as unreadable, never guessed. Numbers in scientific notation match their plain spelling (`1.0e+02` and 100). Data inside a supplied `.zip` ("S1 Data.zip") is read too: only tables, workbooks, data frames and text are extracted, into the run's own cache, and cited as `<archive>/<member>`; guards cover path traversal, encrypted members, nested archives and zip bombs (size and ratio caps on the bytes actually read), and code inside an archive is never extracted.

**2. Methodology compiler.** One model call (plus at most one repair) returns the main claims with verbatim quotes, the printed numbers, and up to 20 blind tests: which table, which rows, which grouping, which estimator. A deterministic validator rejects a test that contains its own target, cites a missing file, column, value or model level, declares an input it never uses, or reads one cell as two inputs. Claims whose quote is not in the files are dropped.

- **Coverage round.** Printed values that no accepted test checks get up to 16 more tests, prioritising each claim's central result and both sides of every stated comparison, with their own repair round. A test bound to several different printed numbers at once is unbound first, so each value can be rebound to the right test.
- **Near-miss labels.** A category label the model misspells ("mixed-anonymity" for the data's "mixed-anonymous") is repaired to the data's own spelling, with a warning. A printed percent the model wrote as a proportion ("75%" as 0.75) is restored rather than dropped, and a row label cut short in the table summary selects its row when it begins exactly one row's label.
- **Code round.** Printed values that still no test checks, and that no operator can compute (a median across tumour types of a per-type share, a set operation across sheets), may get up to 8 short Python scripts. Each gets one trial run and one repair; see step 3.

**3. Blind executor.** Nineteen trusted operators run each accepted test from its specification alone:

| Family | Operators cover |
|---|---|
| Counting and description | counts, rates, grouped aggregates, sums, lookups, log2 fold changes, sign consistency, formulas, erratum checks |
| Tests of association | binomial tests and standard errors; chi-square and Fisher tests; the 2×2 odds ratio with its Woolf interval; the Mantel-Haenszel common odds ratio |
| Group comparisons | two-group, paired and k-group tests; correlations |
| Models | linear regression with categorical predictors, interactions and the F test of one term (ANCOVA, two-way ANOVA); logistic regression with adjusted odds ratios and Wald intervals; classification metrics |

Each run writes a receipt: input anchors, parameters, the operator's code hash and the computed value. When an outcome column has blank rows, a rate is also reported over complete cases; a printed value that matches only that rate counts as a match under an assumption, with the denominator choice documented. Supplied code is indexed and cited by line, never executed.

> **Checked code lane.** A model-written script must pass a static allowlist: no imports, no file, network or process access, no names or attributes that start with an underscore, no `eval`, `exec`, `getattr` or `query`, and it must assign `result`. It runs in a separate `python -I -B` process, in an empty temporary folder, with every key-like environment variable removed, builtins cut down to plain data functions, a runtime audit hook that refuses file opens outside the Python install, writes, processes, network and non-numeric imports, and a 25 s limit. Its result is **confirm-only** (step 4), and the report shows each script's code. This is a restricted process on the host, not a container.

**4. Trusted comparator.** The only component that sees both numbers, built never to round a discrepancy away:

| Quantity | Match | "Close, does not round" (counts as agreement, and says so) | Never close |
|---|---|---|---|
| **Estimate** (mean, slope, percentage) | rounds to the printed digits (`73%` and 0.729) | within one unit of the last digit, or 1% | anything further |
| **p-value** | rounds to the printed digits | within that margin, on the same side of every level 0.1 … 0.0001 | across a level: printed 0.049, recomputed 0.0504 |
| **Count** | exactly equal | never | off by one |
| **Printed as approximate** ("nearly 50%") | within 10% | | a p-value across a level |

It also checks bounds (`P < 10⁻⁹⁶`), reversed signs, and estimators the methods leave open. A printed p-value is compared only with a p-value. **A script's result can confirm a printed value but never refute it**: a mismatch is reported as an "unconfirmed discrepancy" and does not count against the claim. A script's p-value never counts either way, since its test, sidedness and sample cannot be established from the numbers.

**5. Blind re-check.** A failed comparison means either the paper is wrong or the test misread it. One model call per paper audits each failure with every printed form of the target replaced by `[masked]`, so it cannot fit a test to the answer. It answers `method_correct` (the failure stands), `revise_sir` (it names the defect and supplies a corrected test, which goes through the same validator, executor and comparator) or `schema_insufficient` (the comparison is withdrawn). A re-check that names a defect but resubmits the same computation, or confirms a test while its own reason describes a defect, does not confirm it. When a re-check shows that a test read the wrong item, the claim's other failed tests that read the same table are left unchecked too.

**6. Adjudicator.** Each claim gets a `verification_scope` derived from what ran: `raw_reproduction` (a printed number recomputed from observation-level rows), `summary_arithmetic`, `static_inspection` or `unassessable`. One model call writes the dossier, but its verdicts are bounded:

| What the checks found | Allowed verdicts (default first) |
|---|---|
| Nothing compared, or the evidence cannot test the claim | ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square) |
| Every printed value checked, all match | ![Verified](https://img.shields.io/badge/Verified-22C55E?style=flat-square) |
| The checked values match, some printed values unchecked | ![Verified](https://img.shields.io/badge/Verified-22C55E?style=flat-square) if the checked values carry the central result, or if every part the files can test was checked and the rest needs evidence the folder lacks (listed as missing information); otherwise ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square) |
| A match only under an alternative estimator the methods leave open | ![Verified](https://img.shields.io/badge/Verified-22C55E?style=flat-square), with the estimator sensitivity reported as a problem |
| A mismatch or reversed direction in a number the claim states, by a procedure the paper fixes | ![Contradicted](https://img.shields.io/badge/Contradicted-DC2626?style=flat-square) (Verified is allowed when other parts of the claim match) |
| A failed statistic whose procedure the paper only cites or does not state | ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square); the discrepancy is reported |
| A mismatch found only by a model-written script | ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square); reported as an unconfirmed discrepancy |
| Raw-data estimates all off by one shared factor | ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square), never Verified; the factor is reported |

> **Every number in the claim's statement counts**, so a claim cannot be Verified on its sample size alone. Discrepancies that decide no verdict are still listed among the dossier's problems, each with its caveat.

**7. Citation firewall.** Deterministic checks first: each evidence ID exists and belongs to the paper, computed results cite an intact receipt, quotes occur in the cited page or cell, and every number is printed in the cited evidence or produced by a cited receipt. Then one batched entailment call per dossier catches "correct quote, wrong conclusion", with one repair attempt. Anything still failing is removed, and an unsupported verdict becomes Cannot be assessed.

**8. Collection summary.** One model call, checked by the same firewall. "Shared data" needs a detected signal (an identical file, accession or named cohort), and a conflicting finding must cite two papers.

### Guards Against Our Own Errors

A failed comparison is often the reviewer's mistake, not the paper's. Each rule below came from a live run, has a unit test, and names no paper. Each sets aside one recognizable error of the test and keeps the discrepancy in the dossier; **none widens what counts as a match.**

| Error of the test | What it looks like |
|---|---|
| **Wrong cell** | a lookup that misses while the printed value sits in another cell of the same table (both cells are named) |
| **Complement** | a false-positive rate graded against a printed specificity |
| **Subtotals** | a column summed together with its own subtotal rows |
| **Unit slip** | data in picometres graded against a bound in nanometres |
| **Partial table** | a record count from a table that lists only part of the population: a coverage gap, not a contradiction |
| **Guessed model coding** | a failed logistic, adjusted linear or Mantel-Haenszel value never contradicts a claim on its own, since reference levels and covariate forms the paper does not state are assumptions |
| **Wrong unit of analysis** | a mean over every observation graded against one value per participant |
| **Two misreadings that agree** | a correction that fails too leaves the value unchecked, even when both readings miss on the same side |
| **Wrong quantity** | "P < 10⁻⁹⁶" once graded against a median sensitivity of 0.70 |
| **Wrong class sizes** | an accuracy recomputed from per-class recalls with equal class sizes where the paper's classes differ |
| **Part of a printed form** | one end of a printed range graded as the value; a number read from a flattened figure grid; a printed number that is a group label ("P = 2.1"); the printed value itself used as a formula input |
| **A stated range** | a value inside a printed "12 to 15%" range is a match, not a miss |
| **Denominator from a list** | a rate whose denominator is only the IDs an events table lists |
| **Unit prefix** | 596.9 for 0.6, or nm against µm |
| **Nominal size** | "200 nm" beads measured as 210 |
| **Other weights** | a weighted mean recomputed under weights the paper did not use |
| **Self-declared departure** | a test whose own stated assumptions say it departs from the paper's method |

---

## Results

### Speed and Cost per Paper

Five papers ran in parallel from one command. "Wall time per paper" is the run's time divided by its papers; "each paper's pipeline" is one paper's own time from start to finish. Costs use each provider's listed prices, as `run_report.json` estimates them.

| Model (provider) | Code | Wall time per paper | Each paper's pipeline | Cost per paper |
|---|---|---|---|---|
| `gpt-6.2-sol` (OpenAI, **recommended**) | snapshot 4 | **68 s** starter (341 s run), **100 s** multi-field (499 s) | 184–458 s | **\$0.27**, **\$0.33** |
| `claude-sonnet-5-5` (Anthropic) | latest code, starter only* | **44 s** (221 s run) | mean 156 s, at most 187 s | **\$0.50** (at most \$0.67) |
| `claude-sonnet-5-5` (Anthropic, **fast**) | snapshot 4 | **14 s** (71 s), **32 s** (158 s) | 37–48 s; 141 s for one theory paper | **\$0.24**, **\$0.30** |
| `gpt-6-luna` (OpenAI, budget) | earlier | **25 s**, starter only (124 s) | | **\$0.011** |
| `gemini-4-hydrogen` (Google) | earlier, before rate-limit back-off | **50 s**, starter only (252 s) | | **\$0.131** |
| `deepseek-v4.1-flash` (Neuralwatt, development) | snapshot 19 | **60 s** starter (299 s), **78 s** multi-field (388 s) | 223–264 s and 226–358 s | **\$0.053**, **\$0.063** |

> Snapshots after 4 added operators, judgment rules, the coverage round and the HTML report; the checked code lane came after snapshot 19. `gpt-6.2-sol` was not re-run after snapshot 4.
>
> \* The latest-code `claude-sonnet-5-5` run used the pipeline code unchanged, but its model calls went through a local test harness that routes them via the Claude Code CLI on a subscription, not an API key. Its cost is an estimate from its token counts (738k in, 103k out) at the listed \$2 / \$10 per million tokens. More model calls per paper than on snapshot 4 (coverage and code rounds) explain the higher cost.

The Gemini key had a low quota: 6 of 19 calls were rate-limited, so 3 of 5 dossiers were deterministic fallbacks; the back-off added since makes a low quota slower, not worse. Machine: Windows 11 laptop, AMD Ryzen 7 8845HS (8 cores), 15 GB RAM, Python 3.12, 2026-12-09.

### Verdicts

| Run | Claims | ![Verified](https://img.shields.io/badge/Verified-22C55E?style=flat-square) | ![Contradicted](https://img.shields.io/badge/Contradicted-DC2626?style=flat-square) | ![Cannot be assessed](https://img.shields.io/badge/Cannot%20be%20assessed-6B7280?style=flat-square) |
|---|---|---|---|---|
| `gpt-6.2-sol`, starter / multi-field | 37 / 34 | 10 / 15 | 0 / 0 | 27 / 19 |
| `claude-sonnet-5-5`, latest code, starter | 30 | 22 | 0 | 8 |
| `claude-sonnet-5-5`, snapshot 4, starter / multi-field | 21 / 21 | 11 / 5 | 0 / 0 | 10 / 16 |
| `gpt-6-luna`, starter | 29 | 9 | 0 | 20 |
| `deepseek-v4.1-flash`, snapshot 19, starter / multi-field | 39 / 38 | 18 / 21 | 0 / 0 | 21 / 17 |

All 35 dossiers of the runs in this table were full, none degraded. We audited every Verified claim by hand. Of `gpt-6.2-sol`'s 25, about 20 are sound and 5 partial (a multi-part claim with one part checked, and the rationale says so), and **none overclaims**. Of `claude-sonnet-5-5`'s 16, 11 are sound, 4 partial and 1 overclaims (Herbicide claim 5: only the leaching figure was recomputed).

Every verdict of the latest runs was audited against the files, and **no false contradiction remains**. Claim selection varies between runs: three consecutive starter runs of the development model (snapshots 17 to 19) gave 22, 21 and 18 Verified, and five `claude-sonnet-5-5` starter runs since the checked code lane gave 21 of 27, 26 of 31, 23 of 28, 21 of 28 and, on the latest code, 22 of 30, with 0 contradictions every time; the spread comes from which claims the model selects, not from the checks. In the snapshot-19 starter run, 12 of the 21 Cannot be assessed are claims the folder cannot test: model estimates that need participant-level data not supplied, results shown only as images, and outside facts.

> Every main claim is listed, 38 to 39 per collection; those the folder cannot test are marked Cannot be assessed.

### A Separate Check of the Citations

The firewall checks its own output, so its counts are not independent evidence. A separate audit checked two earlier five-paper runs (starter and multi-field, code as of about 03:20 on 2026-12-09) against the original files, using its own scripts rather than the project's resolver or models; it was done by a separate AI coding-assistant session. Full log: [`docs/citation_audit.md`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/docs/citation_audit.md).

| Check | Result |
|---|---|
| **Existence** (every assertion) | All **905** anchors behind the runs' **497** assertions resolve; every quote appears at a location its assertion cites; **no citation was fabricated** |
| **Meaning** (seeded sample of 115 assertions, read one by one) | **79** correct · **20** right location, weak support · **2** wrong location · **14** unsupported (the cited evidence does not back the assertion) |
| **Causes** | 14 of the 16 failures came from five defects in tests or adjudication, which produced three false contradictions: a denominator bound to a single row, group labels not checked against the data, the sign of "reduced by X%", an adjudicator that saw only the start of each page, and a value matched in a neighbouring cell. **Each is fixed in the submitted code, with a unit test.** |

### Latest Changes

After snapshot 19 and the earlier `claude-sonnet-5-5` runs, these general changes went in; the latest-code `claude-sonnet-5-5` rows above measure them.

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

### An Audit of an Earlier `claude-sonnet-5-5` Run

A further audit checked all 27 verdicts of one `claude-sonnet-5-5` starter run against the papers and data. It was done by ten AI agents, and a second agent tried to refute each finding. It found **no false Verified verdict**. The errors went the other way: 4 claims left as Cannot be assessed should have been Verified. The fixes are general:

- a printed percent written as a proportion ("75%" as 0.75) is restored instead of dropped;
- a row label cut short in the table summary selects its row when it begins exactly one row's label;
- a lookup of a supplied table is worded "looked up", not "recomputed";
- "a blind re-check found the test follows the paper's described method" is written only when the paper states the method, not when it only cites another paper;
- the scope sentence no longer claims that observation-level data is missing, and the adjudicator never writes "all figures reproduce" while values went unchecked.

### Beyond the Starter Papers

"Works on any field" needs evidence, so the system also ran on 25 open-access PLOS papers (24 PLOS ONE, 1 PLOS Biology), each with the authors' data and, for many, their code. No rule or prompt depends on them. Five of them form the multi-field collection above (organizational behavior, experimental optics, agricultural and environmental science, mathematical finance, sports biomechanics). The other 20 range from infection epidemiology and radiation oncology to experimental economics, marine biology, computational linguistics and materials science. On the code one step before the final (snapshot 17) they gave **149 claims: 38 Verified, 7 Contradicted, 104 Cannot be assessed, in 953 s for \$1.09 (\$0.054 per paper)**. 19 of the 20 dossiers were full; for one paper the model's reply was cut off at its output limit and the paper got a minimal dossier, a case that now gets one shorter retry.

Each of the 7 contradictions was audited. **4 are real discrepancies in the papers' own numbers** and recompute the same on every run. The other 3 were false, all in one paper: an accuracy recomputed from per-class recalls with equal class sizes where the paper's classes differ (144 and 72); this is fixed in the latest code, with a unit test.

| Paper | What the paper prints | What its own files show |
|---|---|---|
| **Radiotherapy and oral mucositis** | an age range of 32–73 | the supplied cohort's youngest patient is 21; its size, median age, upper bound and grade distribution match |
| **Risk aversion and job offers** | t = −8.08 for the paired comparison of two salary offers | the same paired comparison gives t = −38.92, while the means, SDs, medians and the p-value bound all reproduce |
| **Risk aversion and job offers** | 18% always stay home, 21% always leave | the data flag 19.2% and 22.3% of the 7,216 analyzed participants; the sample size and the 13.5% exclusion rate reproduce |
| **California carbon budget** | the default range is 34% of the mean | it recomputes to 31.2%; the maximum, the mean and the alternative percentage match |

### Two Examples

**An estimator the paper names.** CancerSEEK (Cohen et al. 2018), claim 3: "median 73% for stage II". The test computed the positive rate for stage II patients in each of the 8 cancer types of supplementary Table S4, then took the median of the 8 rates, the paper's estimator: **0.7287, which rounds to the printed 73%**. The pooled rate (314/497 = 0.632) is recorded in the receipt but not used. Stage I and III also match. (Earlier development run, 2026-12-09.)

**A discrepancy the files cannot settle.** Strittmatter et al. (1993) print Z = 2.44 for the difference in APOE-ε4 allele frequency between patients (0.50 ± 0.06) and controls (0.16 ± 0.03). The frequencies and standard errors reproduce, but the usual Z for two independent estimates gives 4.855 from them (5.07 with the standard errors rounded as printed). The paper only says it "applied the Z statistic as outlined by Schellenberg et al. (17)", so our formula is an assumption. In the snapshot-4 runs the blind re-check of both `gpt-6.2-sol` and `claude-sonnet-5-5` classed the procedure as "cited only", quoting that sentence, and the claim is **Cannot be assessed** with the gap listed among the dossier's problems.

The checked code lane keeps that judgment. The paper prints P = 0.014; a script's unpooled two-proportion z test gives a p-value below 10⁻⁴ (about 1.2 × 10⁻⁶). Because a script's p-value never counts, this is reported as an unconfirmed discrepancy, never a contradiction, and a regression test holds it there.

> The review shows the discrepancy without accusing the paper of an error it cannot prove.

---

## Documented Failure

**False contradictions from tests that misread the paper.** Full traces: [`docs/documented_failure.md`](https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine/blob/main/docs/documented_failure.md). In the first full live run, three claims came out Contradicted although the papers' numbers are right:

| Paper, claim | What the test did wrong | Computed vs printed |
|---|---|---|
| Parsons et al. 2008, claim 8 | Divided 11 altered samples by themselves: the table it read lists only altered samples, and a footnote names all 22 | 100% vs 50% |
| Meigs et al. 2008, claim 6 | Two net reclassification improvements left out cells of the reclassification table | −0.907 and 1.328 vs 2.60% and 2.13% |
| Cohen et al. 2018, claim 8 | A filter kept healthy controls among the patients | 1617 vs 805 |

**Why it happened.** Every test had passed the validator, and the comparator was right that the numbers differed. But an accepted test's result was treated as evidence, so any disagreement became a contradiction. The Parsons receipt even showed the warning sign (k = n = 11), and nothing read it.

**The fix.** The blind re-check (step 5). In the live re-run it named the defect in all four misread tests, and each corrected test reproduced the printed value exactly (0.5, 2.598, 2.130, 805), so the three claims became Verified with both receipts shown. A fifth failed test (Parsons, 1.441 against 1.51 mutations per Mb) was confirmed as following the paper's method, so that contradiction stood. No re-check prompt contained a target value.

**The same failure, in new forms.** Later runs exposed more tests that misread a paper: a group's share computed with its own count as the total, a column summed with its subtotal rows, a false-positive rate graded against a specificity, a target graded against the mean of four objectives' values, and an accuracy recomputed with the wrong class sizes. Each became a general rule with a unit test (see *Guards Against Our Own Errors*). At the same time the comparator was tightened, so fixing our errors never excuses the paper's: rounding is exact, a p-value never crosses a significance level and a count never misses by one.

> **Remaining risk.** The re-check is a model's judgment; a wrongly withdrawn contradiction lands on Cannot be assessed, never Verified. Our audit also found a few Verified verdicts that rest on a partial check of a claim's direction or trend: one representative item checked, or a significance threshold without the sign.

---

## Design Choices and Why

| Choice | Why |
|---|---|
| **A blind executor; only the comparator compares** | A test that knows its target can be bent until it hits it. The model that designs a test has read the paper, but it never sees the number its test is graded against and never grades its own work. |
| **Built-in operators first; model-written scripts only to confirm** | Operators are deterministic, auditable (a code hash on every receipt) and independent of column names. Scripts reach values no operator can, but a script can misread the paper's method in ways no check catches, so it may verify a value and never refute one. |
| **A re-check blind to the target** | Shown "50%", it could try denominators until one hit 50%. |
| **Verdicts bounded by the checks; scope reported separately** | No Verified without a match that carries the claim, no Contradicted without a failed check, and readers see how deep each check went. |
| **Deterministic firewall first, then one batched entailment call** | Free checks catch invented anchors, quotes and numbers; one call per dossier catches wrong conclusions cheaply. A fabricated citation scores zero, so removing beats printing. |
| **Evidence from the input folder** | Errata checks read the paper and any corrections supplied alongside it under Rule 5(a)(i). Model calls are tool-free, and prompts mark paper text as untrusted. |
| **Cited datasets not downloaded, supplied code not run** | Rule 5a would allow both. We trade coverage for determinism and safety: a run depends only on the paper folder and the model API. |
| **No AGPL or GPL dependencies; nothing specific to a paper** | Compatible with the MIT license. No rule, regex or prompt names a field or paper; the starter papers are only regression tests. |

---

## Reliability: Every Paper Gets a Dossier

A missing review scores zero for that paper, so each paper has its own worker, model client and checkpoints.

| Situation | What happens |
|---|---|
| A paper's model calls fail | That paper alone degrades: to a deterministic dossier built from its checks or, if nothing was compiled, a minimal dossier quoting its claims as Cannot be assessed |
| A paper runs late | A deadline (1,200 s per wave of parallel papers, at least 2,400 s) gives it a fallback dossier; every dossier is validated before exit, and `--resume` reuses checkpoints |
| HTTP 429, 503 or 529 | All calls to that provider pause with growing back-off |
| A reply cut off at the output limit | One shorter retry instead of a fallback dossier |
| The account runs out of credit | Seen live: during a 20-paper run every call after the credit ran out failed with HTTP 402, and all 20 dossiers were still written (4 full, 2 deterministic, 14 minimal, 0 missing), each paper's error recorded. That run is not a quality result |

---

## Models and Providers

One API key is enough; the provider is picked from whichever key is set, in this order:

| Key variable | Provider and API | Default model (fallbacks) | Listed USD per 1M tokens in / out |
|---|---|---|---|
| `OPENAI_API_KEY` | OpenAI, Chat Completions | `gpt-6.2-sol` (`gpt-6.1-terra`, `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.1`) | \$2 / \$10 |
| `ANTHROPIC_API_KEY` | Anthropic, Messages API | `claude-sonnet-5-5` (`claude-sonnet-5`, `claude-haiku-5-5`) | \$2 / \$10 |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Google, Gemini's OpenAI-compatible endpoint | `gemini-4-hydrogen` (`gemini-3.8-flash`, `gemini-flash-latest`) | \$1.50 / \$7.50 |
| `NEURALWATT_API_KEY` | Neuralwatt, OpenAI-compatible (development only) | `deepseek-v4.1-flash` (DeepSeek V4.1 Flash) | \$0.15 / \$0.60 |

> **Which key?** `OPENAI_API_KEY` (`gpt-6.2-sol`) is recommended for review quality: on ten papers it extracted 71 claims and verified 25, against 42 and 16 for `claude-sonnet-5-5`, and none of its Verified claims overclaimed. `claude-sonnet-5-5` is the fast alternative. `REVIEWER_LLM_MODEL=gpt-6-luna` costs about a cent per paper but left 20 of 29 starter claims Cannot be assessed.

- **Model choice at run time.** At the first call the client lists the key's models (no tokens used) and takes the first listed default, else the newest release of the same family, so a retired model name does not break a run. `REVIEWER_LLM_PROVIDER` and `REVIEWER_LLM_MODEL` override this, and `run_report.json` records the model behind every call.
- **One model for every role**, vision included. No embeddings, OCR engines or local models; no model was trained or fine-tuned. Claim extraction and the re-check use `medium` reasoning effort, everything else `low`.

---

## Running It

```bash
git clone https://github.com/ZekkJJ/Scientific-Evidence-and-Reproducibility-Engine reviewer && cd reviewer
uv sync
export OPENAI_API_KEY='<your key>'    # or ANTHROPIC_API_KEY, or GEMINI_API_KEY
uv run review --input /path/to/paper_folder --output /path/to/output
```

| | |
|---|---|
| **Windows** | `$env:OPENAI_API_KEY = '<your key>'` in PowerShell |
| **Input** | one paper folder (`paper.pdf`, `README.md`, optional `data/` and `supplements/`, including `.zip` archives of data) or a collection of them |
| **Exit status** | 0 only when every paper has a valid dossier |
| **Without a model** | `--no-llm` runs the deterministic stages only |
| **Report** | `uv run review-report <output folder>` rebuilds `report.html` from a finished run |
| **CI** | **Continuous integration** runs on every push, offline and with no key: the suite on Ubuntu, Windows and macOS with Python 3.12 and 3.13; a CLI smoke test that reviews three synthetic papers with `--no-llm` and validates every output; line coverage (91%, measured in-process); a licence audit that fails on any GPL-family or unknown licence; pip-audit on the locked dependencies; and gitleaks over the full git history. |
| **Tests** | 689, no key or network: unit tests, end-to-end runs with a fake model, a 14-case adversarial matrix, and 24 starter-collection regressions when the data are present |

---

## Limitations

- Supplied code is never executed in this version; it is indexed as text for line citations. Public datasets a paper cites are not downloaded.
- Model-written scripts run on the host in a restricted separate process (an allowlist, an audit hook, no keys, a time limit), not in a container. Docker is not used. A value verified by a model-written script rests on that script's reading of the method, which the report shows but nothing checks independently. Scripts are confirm-only, and a script's p-value never counts.
- Figures are read only on image-only pages; numbers shown only in a chart become missing information. Pages with a text layer are not sent to a vision model, so labels inside raster figures and plotted values are not read.
- A value printed to one significant digit gets a one-unit allowance (a printed 0.02 accepts 0.01 to 0.03). Such a match is labelled "close to, but does not round to" the printed value, and the review lists it.
- Analyses the operators cannot express (mixed or survival models, for example) are checked through printed numbers where possible, otherwise Cannot be assessed.
- Testability is decided when claims are extracted, so a claim that a summary table could test may still be marked untestable. In the audited `claude-sonnet-5-5` run, a Mathys claim that pathology-associated cell subpopulations are enriched with female cells was left Cannot be assessed (as in each of four such runs), although, according to the audit, the FDR-corrected Fisher p-values of supplementary Table 5 would check it at summary level, and the same table shows an exception (Opc1 is male-enriched).
- Problem-finding misses interpretation errors that the numbers do not reveal. Meigs et al. describe the net reclassification improvement as having "appropriately reclassified 4.1% of the participants", but an NRI is the sum of two within-group net proportions (among cases and among non-cases), not a share of participants. The review verified the 4.1% value, correctly, but did not flag the wording.
- Claim extraction varies between runs on the same papers, so verdicts can too: three `claude-sonnet-5-5` starter runs of the same code verified 21 of 27, 26 of 31 and 23 of 28 claims. A wrong test that happens to match is not re-checked. Whether checked values carry a claim's central result is a model judgment inside fixed bounds.
- The conservative rules can under-call problems: a correction that also fails leaves the value unchecked, a failed model-based value never contradicts on its own, and a shared-factor discrepancy is Cannot be assessed, not Contradicted.
- Every provider has run live end to end, but the twenty-paper run used the development provider only, and the latest-code `claude-sonnet-5-5` run went through a CLI harness rather than an API key.

---

## Credits and Licenses

The project is MIT-licensed. Reused libraries, with versions pinned in `uv.lock`:

| Package | Version | License |
|---|---|---|
| openai | 3.65.0 | Apache-2.0 |
| anthropic | 2.18.0 | Apache-2.0 |
| pypdfium2 | 5.15.2 | BSD-3-Clause / Apache-2.0 (PDFium) |
| pdfplumber (installed, not yet called) | 0.11.11 | MIT |
| python-calamine | 0.10.0 | MIT |
| openpyxl | 3.1.5 | MIT |
| xlrd | 2.0.2 | BSD |
| rdata | 1.1.0 | MIT |
| pandas | 3.1.2 | BSD-3-Clause |
| scipy | 1.18.1 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pytest (dev) | 9.2.0 | MIT |

Transitive dependencies include numpy (BSD-3-Clause), pdfminer.six (MIT) and xarray (Apache-2.0); the environment is managed with uv.

**Models.** DeepSeek V4.1 Flash, served by Neuralwatt, for development and the collection runs; Gemini (`gemini-4-hydrogen`) for one live run; OpenAI (`gpt-6-luna`, `gpt-6.2-sol`) and Anthropic (`claude-sonnet-5-5`, `claude-haiku-5-5`) for the per-model measurements. No model was trained or fine-tuned.

**Data.** The competition's five starter papers (Meigs et al. 2008; Cohen et al. 2018; Strittmatter et al. 1993; Parsons et al. 2008; Mathys et al. 2019), with their data and supplements, used for development and regression tests. 25 open-access PLOS papers (Creative Commons licenses) with their supplementary files, used only for the generalization check, the saved example reviews of five of them in the repository's `examples` folder (with attributed excerpts) and, for one of them (10.1371/journal.pone.0278651), the screenshots above: 10.1371/journal.pone.0354236, 10.1371/journal.pone.0134616, 10.1371/journal.pone.0131200, 10.1371/journal.pone.0343055, 10.1371/journal.pone.0278651, 10.1371/journal.pone.0222321, 10.1371/journal.pone.0237515, 10.1371/journal.pone.0346251, 10.1371/journal.pone.0309689, 10.1371/journal.pone.0253404, 10.1371/journal.pbio.2002731, 10.1371/journal.pone.0229130, 10.1371/journal.pone.0146310, 10.1371/journal.pone.0299196, 10.1371/journal.pone.0245261, 10.1371/journal.pone.0195907, 10.1371/journal.pone.0251346, 10.1371/journal.pone.0288548, 10.1371/journal.pone.0326146, 10.1371/journal.pone.0264695, 10.1371/journal.pone.0288453, 10.1371/journal.pone.0255597, 10.1371/journal.pone.0161327, 10.1371/journal.pone.0353469 and 10.1371/journal.pone.0234688. All keep their own licenses and none is in the repository. No other datasets were used.
