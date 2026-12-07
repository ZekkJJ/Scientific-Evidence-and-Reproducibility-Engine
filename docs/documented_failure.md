# Documented failure: false contradictions from tests that misread the paper

**Where it happened:** the first full live run on the five starter papers (2026-12-07, model `deepseek-v4.1-flash`).
Two claims came out **Contradicted** although the paper's numbers are right. In both cases the compiler built a
recomputation test that misread the paper's data, and nothing downstream questioned the test. The trusted
comparator correctly found that the test's result differed from the printed value. But the test itself was
wrong, so the mismatch said nothing about the paper.

The traces below are the system's own pre-fix output: the SIR test, its receipt, the comparison and the verdict.
Claims are paraphrased; numbers and anchors are as recorded.

---

## Trace 1: Parsons et al. 2008 (glioblastoma), claim 8

**Claim (paraphrased):** CDKN2A is the most frequently altered of the candidate cancer genes, altered in about half
of the tumours (Table 2).

**Test T005, as compiled:**

| Field | Value |
|---|---|
| operation | `grouped_rate`, pooled |
| input | `data/ParsonsGBM08.rda`, data frame `GeneAlterGBM` |
| population | `Gene__symbol == CDKN2A` |
| event | `Type == Del`, counting distinct `Sample` |
| method evidence | `paper.pdf:p3`, `paper.pdf:p9` |
| assumption | "GeneAlterGBM covers the 22 Discovery-screen samples." |

**Receipt** `R-04_Parsons_2008_Glioblastoma-T005-879b2d6621`: status ok, computed **1.0** (pooled k = 11, n = 11).

**Comparison:** `mismatch` against the printed **50%** (`paper.pdf:p3`), delta 0.5.

**Verdict:** Contradicted (`raw_reproduction`). It fed a Major revision recommendation.

**What went wrong.** `GeneAlterGBM` has one row per alteration. Samples without an alteration are absent, so the 11
distinct samples in the population are exactly the 11 samples with a CDKN2A deletion. The test divided them by
themselves. The right denominator is the 22 Discovery Screen samples named in the Table 2 footnote (p9):
11 / 22 = 50%, exactly the printed value. The test's own assumption was false, and no step checked it. The receipt
showed the warning sign (k = n) and nothing read it.

---

## Trace 2: Meigs et al. 2008 (type 2 diabetes), claim 6

**Claim (paraphrased):** adding the genotype score reclassified at most a few percent of participants correctly. The
largest net reclassification improvement (NRI) was in the sex-adjusted model, with smaller, non-significant
improvements in the model with family history and the clinical model.

Table 4 (p9) prints every reclassification cell. The sex-adjusted NRI test (T013) reproduced the printed 4.1%.
The other two failed:

| Test | Inputs (literals from p9) | Computed | Printed | Comparison |
|---|---|---|---|---|
| T014, family-history model | cases up 9, down 17, n 255; non-cases down 218, up 87, n 5875 | **−0.907** | 2.60% | `mismatch` |
| T015, clinical model | cases up 5, down 4, n 255; non-cases down 156, up 101, n 5875 (also *declared* 2, 57 and 56, but never used) | **1.328** | 2.13% | `mismatch` |

Both tests used the expression `((up_cases - down_cases)/n_cases + (down_non - up_non)/n_non)*100`.

**Verdict:** Contradicted (`summary_arithmetic`). The rationale said two of three model-specific NRIs fail
reproduction. The paper was recommended for Major revision.

**What went wrong.** In each model of Table 4, people can move down from two risk rows and up from two. The tests
counted one cell of each kind:

- T014 left out the 2 cases and 252 non-cases who moved from the middle risk row to the lowest.
- T015 declared three of the missing cells as variables (2, 57, 56) and then left them out of the expression. It
  also missed the 4 cases who moved up from the lowest row.

Counting every off-diagonal cell reproduces the paper exactly:

- Family-history model: (9 − (2 + 17)) / 255 + ((252 + 218) − 87) / 5875 = −3.92% + 6.52% = **2.60%**
- Clinical model: ((4 + 5) − (4 + 2)) / 255 + ((156 + 57) − (101 + 56)) / 5875 = 1.18% + 0.95% = **2.13%**

So claim 6 is not contradicted by the supplied evidence. The data were all there, and the test misread them.

---

## Why the pipeline let it through

The validator accepted both tests, and by its own rules it was right to. Every anchor existed. Every literal was
printed on the page it cited. No test carried the value it had to recompute. The comparator did its job too.
The gap was between them: **once a test was accepted, its result was treated as evidence**. Any disagreement became
a contradiction, even when the cause was a test that had misread the paper.

## The fix

1. **Blind re-check of failed tests** (`src/reviewer/compiler/recheck.py`, after the comparator, before the
   adjudicator). Every failed primary test goes to one LLM call per paper. The call is **blind to the printed
   target**. It gets only:
   - the original SIR test;
   - the paper's method excerpts;
   - the input table schemas (row counts, title and footnote rows, column values);
   - the blind ExecutionReceipt.

   Every printed form of the target is replaced by `[masked]`: the number as printed, more precise prints that round
   to it, and its proportion or percent equivalent. No reported value or comparison is sent. For each test the call
   returns one of three outcomes:
   - `method_correct`: the test follows the paper's method, so the contradiction stands. The dossier says that a blind
     re-check confirmed the test.
   - `revise_sir`: the call names the concrete defect and gives **one** corrected test. That test goes through the same
     validator as any compiled test, including the leakage checks against the values it must recompute. It may not
     simply look a printed value up. It runs in the blind executor and is graded by the trusted comparator. The
     original comparison is withdrawn, and the dossier shows **both receipts** side by side.
   - `schema_insufficient`: the supplied files cannot support a faithful recomputation. The comparison is withdrawn
     and that part of the claim is unchecked. The claim defaults to **Cannot be assessed**, even when other values
     matched.

   If a corrected test is rejected or fails to run, the original comparison is still withdrawn. The re-check found
   that test unfaithful, so its mismatch is not evidence. In that case the claim also falls back to Cannot be
   assessed.
2. **Validator: declared formula inputs must be used.** A formula that declares a variable and never uses it is
   rejected at compile time, which triggers the repair call. That alone would have caught T015.
3. **Verdict rules** (`src/reviewer/adjudication/uncertainty.py`). A withdrawn comparison never counts against a
   claim. A corrected test that reproduces the printed value counts in its place. A corrected test that fails too
   leaves the value unchecked (Cannot be assessed by default): it is a second reading that no re-check confirmed, and
   in the first cold run every such case was the re-check's own misreading (see "A second failure mode" below).

**Why the re-check must be blind.** If it saw "50%", it could fit a test to the number: try denominators until one
lands on 50%. That would be a reproduction in name only. Masking keeps the correction honest. The re-check has to
argue from the method and the data structure. Then the comparator alone decides whether the corrected test matches.

**Remaining risk.** The re-check is still a model's judgement. If it withdraws a true contradiction, the review
becomes more lenient, but the claim then lands on Cannot be assessed, not Verified, unless a corrected test actually
reproduces the printed value. If it wrongly confirms a test, the contradiction stands, which is where we were before.
Rule: the re-check must name a concrete defect, or the outcome is `method_correct`.

---

## Outcome after the fix

**How it was run:** live on the five starter papers on 2026-12-07, resuming the first run. The compiled tests were
reused unchanged. Execution, the re-check, adjudication and the linker ran again. The run produced 5/5 full dossiers
with 0 errors in 266.9 s and cost $0.116.

Three papers had failed tests, five in all. The re-check needed one call per paper, plus retries: one call in the run
failed and was retried. The re-check stage took 10.0 s (Cohen), 29.8 s (Meigs) and 113.6 s (Parsons).

| Paper, claim | Failed test | Re-check outcome | Defect it named (paraphrased) | Corrected test | Verdict |
|---|---|---|---|---|---|
| Meigs, claim 6 | T014: −0.907 vs 2.60% | `revise_sir` | Left out the cells of people moving down into the lowest risk column (2 cases, 252 non-cases) | T9014 = **2.598**, `exact_match` | Contradicted → **Verified** |
| Meigs, claim 6 | T015: 1.328 vs 2.13% | `revise_sir` | Counted one up-move and one down-move per group and left out the other off-diagonal cells | T9015 = **2.130**, `exact_match` | (same claim) |
| Parsons, claim 8 | T005: 1.0 vs 50% | `revise_sir` | The denominator counted only the 11 samples in the alteration table, which lists only altered samples, not all 22 Discovery Screen samples | T9005: same rate, denominator 22 cited from the Table 2 footnote (p9) = **0.5**, `exact_match` | Contradicted → **Verified** |
| Cohen, claim 8 | T009: 1617 vs 805 | `revise_sir` | The filter excluded only "Not available" primary-tumour IDs, so rows marked "Not applicable" (healthy controls) were counted as patients | T9009: both labels excluded = **805**, `exact_match` | Contradicted → **Verified** |
| Parsons, claim 6 | T008: 1.441 vs 1.51 | `method_correct` | No defect: the test divides the printed mutation count by the printed number of sequenced bases, as the paper describes | none | stays **Contradicted** |

The Meigs and Cohen recommendations moved from Major revision to Minor revision. Parsons stays at Major revision,
because claim 6 is still contradicted, now with a blind confirmation that the test follows the paper's method.

**Blindness check.** I rebuilt the exact prompts each paper's re-check received. None of the targets (2.60%, 2.13%, 805,
1.51, 50%) appears in them. They contain 3, 2 and 7 `[masked]` markers. The corrected tests are recomputations, not
lookups: two formulas over every Table 4 cell, a rate with a cited denominator, and a count with a corrected filter.
Each one cleared the validator's leakage checks before it ran.

**What the dossier now shows (Meigs, claim 6).** The corrected checks come first: T9014 recomputed 2.598, which matches
the printed 2.60%, and T9015 recomputed 2.13, which matches 2.13%. Then the withdrawn originals: T014 recomputed −0.9075,
and a blind re-check found that the test misread the paper and replaced it with T9014, so that comparison no longer
counts against the claim. Both receipts are cited, so a reader can follow each step.

**Before the run I expected Meigs claim 6 to need `schema_insufficient`.** The re-check chose `revise_sir`, and it was
right: Table 4 has every cell needed, as the hand calculation in Trace 2 shows. `schema_insufficient` is for cases where
the supplied files really lack a needed population, column or denominator. The unit tests cover that path
(`tests/unit/test_recheck.py`).

## A second failure mode: one number graded against several printed numbers

**Found in the first cold run from a clean install** (fresh compile, 2026-12-07). Seven claims came out
Contradicted, against one in the earlier run. Five of them were the reviewer's own errors, of two kinds.

**1. One recomputed number bound to several different printed numbers.** The compiler bound every number in a
claim's sentence to the same test, although the test returns one number:

| Paper, claim | Test | Recomputed | Graded against | What went wrong |
|---|---|---|---|---|
| Cohen, claim 4 | T9007, stage II median | 0.7287 | 73%, 78%, 43% | 78% and 43% are the stage III and stage I medians |
| Mathys, claim 8 | T009, male NFT median correlation | 0.2038 | 0.203, 0.165, 0.108 | 0.165 and 0.108 belong to other pathology measures |
| Parsons, claim 7 | T9011, count of alterations | 127 | 147 amplifications, 134 deletions | a total graded against each of its parts |

A number can equal at most one of several different printed numbers, so the other mismatches say nothing about
the paper. **Fix** (`compare_bound` in `execution/comparator.py`): when a test returning one number (or one number
per group) is bound to printed numbers that differ from each other, its mismatches become `unassessable` with an
"ambiguous binding" note that keeps the raw comparison on record. The same number printed twice ("50%" and
"0.50"), bounds such as "P < 0.05", erratum pairs and values of another kind (a count bound to a percent) are left
alone. A test that matches none of its printed numbers still goes to the blind re-check, which is told only how many
different numbers it was graded against, never their values.

**2. A corrected test that fails too.** Two claims were Contradicted on the strength of the re-check's own corrected
test: Cohen claim 6 (T9009 counted all 1,005 patients against the printed 805; the earlier run's correction
reproduced 805 exactly by leaving out the "Not available" and "Not applicable" rows) and Mathys claim 2 (T9003 counted
756 distinct genes against the printed 1,031). A corrected test is a second reading that no re-check has confirmed.
**Fix** (`assess_claim` in `adjudication/uncertainty.py`): its mismatch is shown, with its receipt, but leaves the
value unchecked (Cannot be assessed by default) instead of contradicting the claim.

**Result.** Replaying the cold run's saved tests and re-check decisions through the new rules (no LLM calls) leaves
two contradictions, and both hold up. One is Strittmatter claim 3: the paper prints Z = 2.44 (P = 0.014), but its own
printed frequencies and standard errors (0.50 ± 0.06 against 0.16 ± 0.03) give Z ≈ 5.07. The other is Parsons claim 5:
1.441 against the printed 1.51 mutations per Mb, which the earlier run also found. Replaying the earlier run
changes nothing (Meigs claim 6, Cohen claim 8 and Parsons claim 8 stay Verified). Tests:
`tests/unit/test_comparator_bindings.py` and `tests/unit/test_recheck.py`.

**What this shows.** Claim extraction varies from run to run: the same paper can yield different claims and
tests. The safeguards therefore have to hold for whatever the compiler produces, not only for the runs we inspected.

## A third failure mode: counting the rows of a table that lists only part of the population

**Found in the final cold run** (2026-12-07, after the fixes above). Three claims came out Contradicted. One is
Strittmatter claim 3 (Z = 2.44 against ≈ 5.07, above). The other two were record counts:

| Paper, claim | Test | Counted | Printed | Why the count differs |
|---|---|---|---|---|
| Cohen, claim 7 | T010, distinct patient IDs in the primary-tumour mutation table | 658 | "805 cancers evaluated" | the table lists the tumours with a detected mutation: 82% of 805 is 660 |
| Parsons, claim 7 | T008 and T009, amplification and deletion records in the alteration table | 82 and 45 | "147 amplifications", "134 homozygous deletions" | the supplied table is not tables S5 and S6, which the sentence cites |

In both cases the blind re-check confirmed the counting method, and it was right: the test counts what it says it
counts. What it cannot see is which records the supplied file holds. A count of a file's rows measures the file,
not the paper's total.

**Fix** (`assess_claim` in `adjudication/uncertainty.py`): a record count (`cohort_count`: rows or distinct IDs of a
supplied table) that differs from a printed total no longer contradicts the claim. The gap is shown with its receipt,
missing information records that the file may cover only part of the population, and the value is left unchecked
(Cannot be assessed by default). The re-check still runs on such tests, so a corrected count that reproduces the
printed total still makes the claim Verified. Rates, statistics and every other test keep their contradictions.

**Result.** Replaying the run's saved tests and re-check decisions (no LLM calls) moves Cohen claim 7 and Parsons
claim 7 to Cannot be assessed and changes no other verdict; Strittmatter claim 3 stays Contradicted. Test:
`tests/unit/test_recheck.py::test_a_record_count_that_misses_the_printed_total_is_a_coverage_gap_not_a_contradiction`.
