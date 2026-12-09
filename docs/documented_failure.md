# Documented failure: false contradictions from tests that misread the paper

**Where it happened:** the first full live run on the five starter papers (2026-12-07, model `deepseek-v4.1-flash`).
Three claims came out **Contradicted** although the paper's numbers are right. In each case the compiler built a
recomputation test that misread the paper's data, and nothing downstream questioned the test. The two traces below
show Parsons claim 8 and Meigs claim 6; the third, Cohen claim 8, is in the outcome table further down. The trusted
comparator correctly found that the test's result differed from the printed value. But the test itself was
wrong, so the mismatch said nothing about the paper.

The traces below are the system's own pre-fix output: the SIR test, its receipt, the comparison and the verdict.
Claims are paraphrased; numbers and anchors are as recorded.

**Contents.** This first failure in full (two traces, the cause, the fix and the outcome), then three later failure
modes of the same family, the last found on 2026-12-09: our own check, not the paper, was wrong. A last section
describes the other side of these fixes: how the comparator was tightened so that they cannot become excuses.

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
two contradictions. One is Strittmatter claim 3: the paper prints Z = 2.44 (P = 0.014), but its own printed
frequencies and standard errors (0.50 ± 0.06 against 0.16 ± 0.03) give Z ≈ 5.07 when the difference is divided by the
combined standard error. The paper computes Z "as outlined by Schellenberg et al. (17)" without defining it, so that
formula is our assumption; see the note at the end of this section. The other is Parsons claim 5:
1.441 against the printed 1.51 mutations per Mb, which the earlier run also found. Replaying the earlier run
changes nothing (Meigs claim 6, Cohen claim 8 and Parsons claim 8 stay Verified). Tests:
`tests/unit/test_comparator_bindings.py` and `tests/unit/test_recheck.py`.

**What this shows.** Claim extraction varies from run to run: the same paper can yield different claims and
tests. The safeguards therefore have to hold for whatever the compiler produces, not only for the runs we inspected.

**A later correction (2026-12-09): Strittmatter claim 3 is not a proven error.** The blind re-check confirmed that our
test follows the paper's method as far as the paper states it, but the paper only cites the Z procedure. A different
formula from the cited work could give 2.44, and the supplied files cannot show which. A failed statistic therefore
counts as Contradicted only when the paper states its procedure (an explicit formula, a named test with its variant,
or code). When the procedure is only cited or not given, the claim is Cannot be assessed and the discrepancy is
reported. The re-check now records which case applies, quoting the paper's sentence, which must be found verbatim
in the paper's files (`compiler/recheck.py`, `_assumed_procedures` in `adjudication/uncertainty.py`; test
`test_a_failed_statistic_counts_only_when_the_paper_fixes_its_procedure`). The rule applies only to values that depend
on a choice of procedure (a test statistic, a p-value, a model estimate); descriptive values always count. In the
final runs (2026-12-09), the re-checks of both `gpt-6.2-sol` and `claude-sonnet-5-5` answered "cited only", quoting
the sentence that it "applied the Z statistic as outlined by Schellenberg et al. (17)". Claim 3 is now Cannot be assessed, and the dossier lists the gap among its problems as an "Unconfirmed
discrepancy … the paper does not fix how this value is computed". Every earlier statement below that Strittmatter
claim 3 "stays Contradicted" describes the runs as they were.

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

## A fourth failure mode: our check, not the paper, was wrong

**Found in live runs on the starter papers** (model `deepseek-v4.1-flash`), all but the last in two runs on 2026-12-09,
after every fix above. Each case below produced a Contradicted verdict although the printed number is right. In each case the comparator correctly found that two numbers differed. What was wrong
was our test, or the way we graded it against the printed value.

| Paper, claim | Test as compiled | Computed | Printed | What went wrong |
|---|---|---|---|---|
| Meigs, claim 7 | T003 to T005, `formula` `low_n / total_n * 100` on `data/figure_1b_diabetes_incidence_counts.csv`, with `total_n` bound to the same cell as `low_n` (column `participants_at_risk`, row `genotype_score_min == 7`) | 100, 258.2, 44.13 | 24.9%, 64.2%, 11.0% | Each group's count was divided by the lowest group's count, not by the 2,434 participants at risk |
| Cohen, claim 1 | T009, `sum_check` of column "Patients (n)" in supplementary Table S11 | 2010 | 1005 | Each block of rows ends in its own subtotal, so the whole column counts every patient twice |
| Cohen, claim 2 | T003, `grouped_rate`: share of positive results among the healthy controls of Table S4 | 0.86% | ">99%" (specificity) | The test computed the false-positive rate; its own description said that the complement gives the specificity |
| Parsons, claim 2 | T014, rate of IDH1 mutations among patients under 35 | 47.37% | "nearly 50%" | The paper prints an approximate value; the comparator applied the precision of an exact "50%" |
| Mathys (a live run) | `lookup_value` of one cell of supplementary table S8, row 'amyloid.1' | the value in row 'amyloid.1' | −0.04 | The printed value sits two rows down, in row 'nft.3': the test read the wrong row |

**Meigs, claim 7, in detail.** The re-check saw the masked test and named the defect exactly: "The denominator total_n
is set to the low group's own at-risk count (genotype_score_min == 7) instead of the sum of all three groups' at-risk
counts, so the ratio is trivially 100%." But its corrected test computed the same thing, and the code counted a
revision that changes nothing as `method_correct`. So the dossier said that a blind re-check had confirmed the test,
and claim 7 came out Contradicted. This is one of the two Contradicted verdicts in the run reported in the README
(2026-12-09, 200 s), which ran before the two rules below existed. The other, Strittmatter claim 3 (Z = 2.44 printed,
4.855 recomputed), is a real discrepancy, but not a proven error: the paper only cites its Z procedure (see the
correction at the end of "A second failure mode").

**Why the pipeline let them through.** Each check did what it was built to do. The validator confirmed that every
input existed and was printed where cited, but not that two inputs were different quantities. The re-check code treated
an unchanged test as a confirmation even when the re-check had named a defect. The sum operator summed every row. The
comparator compared a proportion literally even when its complement was the printed quantity, read "nearly 50%" as an
exact 50%, and could not see that a looked-up number sat in a neighbouring cell.

**The fix: one general rule per slip.** None of them names a paper, a column or a value.

| Rule | What it does | Where | Unit test |
|---|---|---|---|
| Same cell | The validator rejects a formula whose two inputs read the same cell | `compiler/validation.py` | `test_a_formula_reading_one_cell_twice_is_rejected` |
| Re-check withdrawal | A re-check that names a concrete defect but resubmits a test that computes the same thing withdraws the comparison (`schema_insufficient`) instead of confirming it | `compiler/recheck.py` | `test_a_named_defect_without_a_real_correction_withdraws_the_comparison` |
| Subtotal rows | When a column is made of blocks that each end in their own exact sum, `sum_check` leaves the subtotal rows out; the receipt lists them and the sum with them | `execution/operators.py` | `test_a_sum_over_a_column_with_subtotal_rows_counts_each_unit_once` |
| Complement | A failed proportion whose complement (1 − p) matches the printed value is set aside | `execution/comparator.py` | `test_a_proportion_whose_complement_matches_is_not_a_contradiction` |
| Approximate values | A value printed with "nearly", "about", "~" and the like matches within 10% | `execution/comparator.py` | `test_a_value_printed_as_approximate_matches_within_ten_percent` |
| Wrong cell | A single-cell lookup that misses while the printed value sits in another cell of the same table is set aside; both cells are named by row label and column header | `execution/comparator.py` | `test_a_lookup_of_the_wrong_row_is_not_a_contradiction` |
| Adjusted versus crude | The compiler and re-check prompts forbid grading an adjusted or model-based estimate with a crude recomputation, or a cross-validated or held-out performance metric with an in-sample fit, and a re-check may not call such a test `method_correct` | `compiler/methodology.py`, `compiler/recheck.py` | none: prompt text, not a deterministic check |

**Found on five papers from other fields.** The generalization run (five open-access PLOS ONE papers, 2026-12-09)
exposed four more slips of the same kind. Each produced a failed or missed comparison that said nothing about the
paper:

| Field | Printed | What the test did | Rule now | Unit test |
|---|---|---|---|---|
| (one of the five) | "rho > 0.96, P < 0.001" | Matched the correlation, then was also graded against the p-value bound beside it | A failed bound next to a value the same test matched is an ambiguous binding | `test_a_failed_bound_beside_a_matched_value_describes_another_quantity` |
| Agricultural and environmental science; organizational behavior | "reducing surface runoff risk by 9% (22.8 to 20.8)"; "0.355 fewer ideas" | Recomputed −8.77% and −0.355, graded as reversed directions | A negative change matches an unsigned number when a decrease word stands next to it in the claim | `test_a_negative_change_matches_an_unsigned_decrease` |
| Experimental optics | "better than 50 nm" | Recomputed 48000 from a file in picometres | A value that agrees after scaling by a power of 1000 is set aside as a unit slip | `test_a_value_that_matches_after_a_metric_prefix_change_is_a_unit_slip` |
| (one of the five) | groups printed as "P = 1", "P = 2.1" | Did not find the computed groups "1" and "2.1" | A group label written with its variable finds the computed group | `test_a_group_named_with_its_variable_finds_the_computed_group` |

All four live in `execution/comparator.py`. The same run also led the validator to reject a group label that does not
occur in its column ('mixed' where the data say 'mixed-anonymous' had run on an empty group).

**What the rules do not do.** Each is narrow, so it cannot hide a real error. The complement rule applies only to
proportions and percents. The wrong-cell rule applies only to single-cell lookups, and a printed value that the table
does not hold stays a mismatch. Subtotals are left out only when the whole column follows the block pattern. The
approximate band needs a hedge word or "~", stops at 10%, and never lets a p-value cross a significance level. An unsigned decrease matches only without an explicit
sign and with a decrease word next to the number in the claim. The unit rule tries only powers of 1000, never applies
to percents, and applies to a bound only when the bound prints its unit, since any value scaled far enough passes an
inequality. A bound is set aside only when another printed value of the same test matched. A comparison set aside by these rules is neither a match
nor a mismatch: that value is left unchecked, and the comparison record names both cells or both readings so a reader can decide.

**What this shows.** The earlier fixes made a failed check prove less: it must survive a blind re-check before it
counts. This round makes the checks themselves harder to get wrong in the same ways. The remaining risk is the same
as before: a slip that no rule anticipates still reaches the re-check, which is a model's judgement.

## A fifth round: false contradictions in the final runs

**Found in the last live runs with the development model** (2026-12-09, code snapshot 8 and the runs before it), and
in an audit of every saved re-check decision. Each case below would have produced, or did produce, a Contradicted
verdict that the paper's numbers do not deserve. Each now has a general rule and a unit test (in
`tests/unit/test_compiler_repairs.py`, `test_operators_models.py` and `test_recheck.py`).

| What happened | Rule now | Unit test |
|---|---|---|
| A 3×3 reclassification table was read twice, by the original test and by the re-check's correction, each time missing different cells; both readings missed a correctly printed 2.60% on the same side, and the old exception counted that agreement | Two failed readings never count against the claim, even on the same side; the agreement is reported as a question for the authors | `test_two_summary_readings_on_one_side_are_detected_for_the_reasons` |
| A logistic or adjusted linear model, or a Mantel-Haenszel odds ratio, missed the printed value under model coding the paper does not fully state | A failed model-based value never contradicts a claim on its own; reference levels, covariate forms and dropped rows are reported as an assumption | `test_a_failed_model_estimate_is_never_a_contradiction_on_its_own` |
| A mean recomputed over every observation was graded against a mean over one value per participant | A mean or SD over a different number of rows than the n printed beside it is not comparable | `test_a_mean_over_another_number_of_rows_than_the_printed_n_is_not_a_contradiction` |
| "After excluding sample X": 993 mutations in the 21 remaining tumours were divided by the bases sequenced in all 22 | Arithmetic after an exclusion that combines numbers printed in different places is a coverage question | `test_arithmetic_after_an_exclusion_on_inputs_printed_apart_is_not_held_against_the_claim` |
| A page printed "P < 10⁻⁹⁶"; the compiler recorded the number without its "P <", and it was graded against a median sensitivity of 0.70 | A printed p-value is compared only with a p-value, never with a rate or a mean | `test_a_printed_p_value_is_compared_only_with_a_p_value`, `test_a_number_the_page_labels_as_a_p_value_is_not_compared_with_a_rate` |
| A re-check answered `method_correct` while its own reason described a defect ("a different quantity from", "does not restrict to"): 1 of the 137 saved re-check decisions across all runs | Such a decision does not confirm the test | `test_a_method_correct_decision_whose_reason_names_a_defect_does_not_confirm_the_test` |
| A supplied CSV wrote numbers in scientific notation (`1.0e+02`), so every row filter on that paper matched nothing | Numbers in scientific notation match their plain spelling | `test_numbers_written_in_scientific_notation_match_their_plain_spelling` |
| A model test named a level (event, reference) with a typo, which would have run on an empty group | The validator checks that every level a model test names occurs in its column | `test_the_validator_rejects_model_levels_that_do_not_occur_in_their_column` |

**One false positive in a measured run.** In the final multi-field run (snapshot 8), Bratton, claim 7, came out
Contradicted: "about 0.57" was graded against the mean of all four objectives' values (0.649). Two of the fixes above
landed after that run (the re-check decision whose reason names a defect, and p-values compared only with p-values).
Replaying the final rules over the run's saved model outputs, with no new model calls, makes the claim Cannot be
assessed and changes no other verdict in that run or in the starter run. The replay is not a new measured run.

**What remains.** Replaying the final rules over every saved run keeps six contradictions, all from the twenty-paper
run (an older snapshot), and each was checked by hand as a real discrepancy in the paper's own numbers. The audit also
found the opposite risk: a few Verified verdicts rest on a partial check of a claim's direction or trend, one
representative item checked, or a significance threshold without the sign. Those claims are not wrong, but the check
behind them is narrower than the verdict suggests.

**Failing safely when the provider fails.** When the development account ran out of credit halfway through a 20-paper
run, every later call failed with HTTP 402. The run still wrote all 20 dossiers (1 full, 4 deterministic, 15 minimal)
and `run_report.json` with 0 missing outputs, and recorded each paper's error. That run is not used as a quality result.

## The other side: no excuses

Every rule above turns a failed comparison into something other than a contradiction. Rules like these could slowly
turn the reviewer into a system that finds reasons to excuse discrepancies. That is not what they are for: each
names one recognizable error of the test, keeps the discrepancy on record, and never widens what counts as a match.
The comparator was tightened at the same time (`execution/comparator.py`, `adjudication/uncertainty.py`):

| Rule | What it does | Unit test |
|---|---|---|
| Rounding is exact | A value matches only if it rounds to the printed digits. A continuous estimate off by at most one unit of the last printed digit, or 1%, is reported as "close, does not round" | `test_tolerance_depends_on_the_quantity_not_on_one_percentage` |
| p-values | A recomputed p-value on the other side of 0.1, 0.05, 0.01, 0.005, 0.001 or 0.0001 is never close (0.049 printed, 0.0504 recomputed) | same test |
| Counts | A count must match exactly; only a count printed as approximate ("about 2,400") is judged as approximate | same test |
| Shared factor | Three or more raw-data estimates of one claim, each off by the same factor of 1.2× or more, leave the claim Cannot be assessed, never Verified, with the factor reported. A near miss is a miss: smaller factors, p-values and counts are never grouped | `test_a_near_miss_is_a_miss_and_only_one_shared_factor_leaves_a_claim_unassessed` |
| Two readings agree | A corrected test that fails too leaves the value unchecked ("A second failure mode", point 2). An earlier version counted the failure when both readings of printed numbers missed on the same side; a live case of two different misreadings that agreed ("A fifth round") removed that exception. The agreement is now reported, never counted | `test_two_raw_data_readings_on_one_side_still_leave_the_value_unchecked` |
| Word-read groups | A failure in a group matched only by the paper's words counts when another value of the same test matches; otherwise it is set aside, with the discrepancy kept | `test_a_group_read_by_its_words_counts_only_when_a_sibling_confirms_the_reading` |
| What the claim states | A failed value the claim's own statement does not print is context; on its own it never makes the claim Contradicted, and it never lets the claim pass as fully checked either (Cannot be assessed by default) | `test_a_failed_value_the_claim_does_not_state_never_contradicts_it` |
| Every printed number counts | Numbers in the claim's statement that no test covers are unchecked values (years and numbers inside names such as IDH1 are skipped). Before this rule, Cohen's "626 patients … a median of 83% and … 63%" was Verified on the 626 alone | `test_numbers_the_claim_prints_but_no_test_carries_are_unchecked_values` |
| Nothing is hidden | Every discrepancy that does not decide a verdict (an assumed procedure, one shared factor, a value beside the claim) is listed among the dossier's problems as an "unconfirmed discrepancy", with its caveat. Before, only confirmed contradictions were listed | `adjudication/facts.py`; no dedicated unit test yet |

**What the strict rules caught.** On the twenty-paper generalization run, Table 1 of a paper on explainable AI for
Alzheimer's diagnosis lists 2,337 for each of three classes in its balanced training column, with a printed total of
7,001. But 3 × 2,337 = 7,011, while the table's other three totals add up. The gap is 0.14%: a comparator with one
1% tolerance would have called it close. The exact-count rule reports it as a mismatch.
