# Citation audit: do the dossiers cite the right evidence?

> **Pre-fix audit, December 9, 2026, at 03:20 AST.** The 79 of 115 result below measures dossiers
> from the snapshot used to diagnose B1–B12. Later regression coverage is in the
> [citation audit tests](../tests/unit/test_audit_fixes.py), [compiler tests](../tests/unit/test_compiler_repairs.py),
> and [masked re-check tests](../tests/unit/test_recheck.py). These tests check individual fixes. The
> 115-assertion semantic audit has yet to be repeated on the final snapshot.

Independent manual audit, 2026-12-09. Scope: Traceability (25 of 100 points; a fabricated citation scores
zero for that claim). The system's own citation firewall checks its output, so its own "passed" counts are not
independent evidence. This audit checks the dossiers against the original files, read directly.

**Runs audited**

- **Run A**: the 5 starter papers (run of 2026-12-09 03:20).
- **Run B**: 5 open-access PLOS ONE papers from five fields (run of 2026-12-09 03:24).

Both runs used the code as it stood at about 03:20. Several `src/` files changed after that, between 03:31 and
03:34. Where the working tree already seems to cover a bug, the bug entry says so. Replay a run before closing any
bug.

## Headline

| | Run A (starter) | Run B (PLOS) | Overall |
|---|---|---|---|
| Assertions sampled | 57 | 58 | **115** |
| Correct | 43 (75%) | 36 (62%) | **79 (69%)** |
| Correct location, weak support | 10 | 10 | **20 (17%)** |
| Wrong location (right content is elsewhere) | 2 | 0 | **2 (2%)** |
| Unsupported (location exists, does not back the assertion) | 2 | 12 | **14 (12%)** |
| Fabricated (location or quote does not exist) | 0 | 0 | **0** |

- **Existence is solid.** A census of every assertion in both runs (497 assertions, 905 anchors) found no anchor that
  fails to resolve. All 79 quotes appear at a location the assertion cites.
- **The failures are about meaning.** In 16 sampled assertions (14%; Wilson 95% interval about 9-21%), the cited
  evidence does not back the assertion, or backs a different location.
  - 14 of the 16 come from five root causes, each seen in a different paper: B1, B3, B9, B10 and B12.
  - Each is a test or adjudication defect. The firewall passes these assertions because every anchor exists.
  - Two of the causes (B1, B12) produce three false "Contradicted" verdicts.
- **Verdict spot-check.** Of 12 verdicts checked, 6 follow from their cited checks and 2 are questionable. The other
  4 do not follow:
  - 3 "Contradicted" verdicts rest on broken tests: Meigs claim 7, and Iwasaki claims 1 and 5.
  - 1 rationale makes a false statement about the paper: Saito claim 1.

The sample has equal quotas per paper, not quotas proportional to each paper's size. The rates are therefore rates
within this sample, not estimates weighted by population.

## Bugs for the code session

Bugs are ordered by impact on the score. The assertion IDs are the dossier `assertion_id` values. The paper names
are short forms of the paper folder IDs. Every fix below is meant to be general, never tied to one paper.

| Bug | Impact | Sampled assertions hit | Short description |
|---|---|---|---|
| B12 | 2 false Contradicted verdicts | 4 unsupported | Recomputed value equals a sibling printed cell; data columns are offset from the paper's labels |
| B1 | 1 false Contradicted verdict | 2 unsupported | Denominator bound to one row instead of the total; re-check names the defect but outcome stays `method_correct` |
| B10 | False statements about pages | 4 unsupported, 1 weak, 1 misfiled; plus collection FE7 | Adjudicator sees only the first 350 characters of each page and writes about "the excerpt" |
| B3 | False data problem | 1 unsupported, 3 run logs; plus collection FE1 | Group labels not checked against the column; an empty group is reported as a data property |
| B9 | False failed check | 1 unsupported | Unsigned "reduce by X%" compared with a signed change; bound check passes any negative value |
| B2 | Wrong row cited | 1 wrong location | Re-citation picks the first cell that prints the number |
| B5 | Weak missing-information items | 10 weak, 1 wrong location | Boilerplate "only summary-level / did not run" items cite pages that do not show the absence |
| B4 | Weak summary quotes | 3 weak | Collection-summary quote is a title or an unrelated sentence on the right page |
| B6 | Noise; missed checks | 6 (minor) | Printed values of the wrong role bound to a test; a test that matched is also listed as could-not-run |
| B8 | Imprecise wording | 2 | Bound comparisons written as "matches"; bound checked across percent/proportion scales |
| B7 | Missed check | 1 (minor) | Complement agreement (specificity from a false-positive rate) filed as could-not-run |
| B11 | Imprecise anchor | 1 | Code quote cited at the whole file instead of its lines |

### B12. Recomputed value matches a neighbouring printed cell: a column/label offset is reported as a contradiction

- **Assertions**: Run B Iwasaki P8, P7, D2 (and M.L2).
- **Anchors**: receipt `R-05_Iwasaki_2022_Hurdles-T006-3819a1fc42`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`,
  `05_Iwasaki_2022_Hurdles:paper.pdf:p4`.
- **What is wrong**
  - The data file has columns `App, TD1 ... TD9`; the paper labels the same ten measures TD1 ... TD10.
  - The test regressed the file's `TD1` column and got adjusted R² = 0.6769, which I reproduce.
  - That is the paper's **TD2** value: Table 3 on p6 prints 0.677 for TD2 in its "Scaled" R² column. The file's
    `App` column gives 0.5365, which Table 3 prints as 0.536 for TD1.
  - All ten file columns match that Table 3 column to within 0.001, at an offset of one.
  - The comparator used 0.527: TD1 in the unscaled column, printed on p1, p4 and p6. With the offset fixed, the
    unscaled values are still 0.003-0.01 below the in-sample adjusted R². That is consistent with the leave-one-out
    `r2_score` in the supplied notebook. At most this is an estimator difference, not a contradiction.
  - The comparator called 0.6769 vs 0.527 a mismatch, and the re-check "confirmed the method". Claims 1 and 5 became
    **Contradicted**.
  - M.L2 then states that the other R² values have no supplied data. The same file holds all of them.
- **Pattern**: a test picks a column by its header text. The file's labels are shifted against the paper's, so the
  recomputed value is a correct value for a different printed cell.
- **Fix**
  - Before recording `mismatch`, compare the recomputed value with the other printed values of the same printed
    table or sentence, including values bound to sibling tests.
  - If it matches a sibling cell and not its own, record `label_misalignment` (unassessable, documented as a data
    labelling problem), never `mismatch`.
  - Better: when a family of columns exists (TD1..TDk), compute the whole vector and align it to the printed column.
    An offset that matches every value is decisive.
  - Give the re-check the column list and the neighbouring printed values, so "confirmed the method" cannot hide an
    offset.

### B1. Denominator bound to a single row; the re-check names the defect but still labels it `method_correct`

- **Assertions**: Run A Meigs P7, D17 (also A7.1-A7.L1, the basis of claim 7 **Contradicted**).
- **Anchors**: receipts `R-01_Meigs_2008_Type_2_Diabetes-T003-2b355c2e17`, `...-T004-d8c68dcf75` and
  `...-T005-cf30ef69be`, plus `01_Meigs_2008_Type_2_Diabetes:paper.pdf:p6`.
- **What is wrong**
  - The tests compute each group's share of the cohort as `group_n / total_n * 100`. But `total_n` is bound to the
    low-score row, not to the column total.
  - The results are 100 (605/605), 258.2 and 44.13 (267/605). With the real total (605 + 1562 + 267 = 2434) the
    shares are 24.9%, 64.2% and 11.0%: exactly what p6 prints.
  - The re-check record lists each defect ("denominator ... set to the low group's ... count"). Yet its outcome is
    `method_correct` "(the re-check proposed no change ...)".
  - The dossier then says a blind re-check "found that the test follows the paper's described method". The re-check
    record shows the opposite.
- **Pattern**
  - A share, rate or ratio whose "total" variable is a single cell.
  - Results that are impossible for a share (100% for one group of three; above 100%).
  - A re-check defect that does not change the outcome.
- **Fix**
  - Let formula variables be column aggregates (sum or count over a filtered column), so a "total" can be expressed.
  - Reject a formula whose two variables have identical bindings. The working tree's new test
    `test_a_formula_reading_one_cell_twice_is_rejected` covers T003, but not T004/T005, where the denominator is a
    different single row.
  - Treat a share outside [0, 100] (or a proportion outside [0, 1]) as a test defect (unassessable), never as a
    mismatch.
  - A non-empty `defect` must never end as `method_correct`. The working tree's `recheck.py` now has a "named a
    defect" branch (`schema_insufficient`). Replay Meigs to confirm that claim 7 flips.
  - Write "follows the paper's described method" only when the re-check named no defect.

### B10. Adjudicator works from page starts and writes about "the excerpt"

- **Assertions**: Run B Saito A1.L1, A2.L1, M.L3 and P.L1 (all unsupported), A7.L1 (weak) and M.L2 (misfiled).
  Also Run B collection FE7.
- **Anchors**: `04_Saito_2026_Discount_Curves:paper.pdf:p17`, `...:p1`, `...:code/numerical_examples.py` and
  `...:paper.pdf:p20:vision`.
- **What is wrong**
  - `adjudication/verdicts.py` `_catalogue` builds the evidence catalogue with `evidence_excerpt(eid, ctx,
    width=350)` and no `focus`. For a page, the model therefore sees only the first 350 characters.
  - On p17 those characters are model definitions. The evidence index holds the whole page (2539 characters), and
    claim 1's values (4.6%, 3.7%, 7.3%) start at character 2161.
  - The adjudicator wrote that p17 shows "model definitions rather than the quoted ... values". It wrote the same
    for the prices on p17. Both are false.
  - The firewall passed these assertions because their quote ("Life annuity value:") does occur on p17.
  - P.L1 says the code has "only parameter initialization" and "no scenario-specific beta values or table outputs".
    The 210-line file sets `ybeta` values (L42-44) and writes a CSV (L202).
  - The claim rationales repeat the false statement, for example claims 1-3: "the cited page excerpt contains model
    definitions".
  - M.L2 says data are *present*, yet it sits under missing information.
- **Pattern**: assertions describe the system's own truncated view ("the pN excerpt", "the code excerpt shown in the
  catalogue") instead of the paper. An absence claim is then checked only for its quote, not for the absence.
- **Fix**
  - Pass `focus` to `evidence_excerpt`: the claim quote, or the reported value text bound to that anchor. Build one
    excerpt per (anchor, claim) when a page serves several claims, and raise the width for PDF pages.
  - Add a prompt rule: assertions are about the paper and its files, never about "the excerpt" or the catalogue.
  - Add a deterministic linker rule for absence assertions ("page X does not contain / shows Y rather than Z"):
    reject one when page X contains the claim's verified quote, or the numbers it says are missing.
  - Do not file an assertion of presence under `missing_information`.

### B3. Group labels not checked against the data; an empty group is reported as a property of the data

- **Assertions**: Run B Wollner P.L3 (unsupported) and collection FE1 (unsupported). D12, D13 and D23 are accurate run
  logs with the same cause.
- **Anchors**: receipts `R-01_Wollner_2026_Brainstorming-T013-520f7d9e06`, `...-T014-ff3a2001fc`,
  `...-T011-7163c5db2f`, `...-T012-e4a3c4b086`, `...-T9015-8f7a2ead07` and `...-T9016-c4cfd107e7`.
- **What is wrong**
  - The tests compare groups `mixed` and `non-anonymous`. The data label them `mixed-anonymous` in the
    between-subject file, and `selektively-anonymous` and `not-anonymous` in the within-subject file.
  - Every condition has 716-767 rows in the within-subject file, and 66-83 participants in the between-subject file.
  - The dossier says "the condition groups were empty". The collection summary asks for files "with non-empty
    condition groups and numeric condition coding". Both describe a label typo as missing data.
  - The regression corrections (T9015/T9016) failed because the condition column is text. The operator cannot
    dummy-code it.
- **Pattern**: a categorical value in a test spec that does not occur in the column. A zero-size group is then turned
  into a statement about the data.
- **Fix**
  - Validation should reject group labels that do not occur in the column, and show the real labels to the repair
    pass. The working tree's new `test_group_labels_must_occur_in_their_column` targets this; replay Wollner.
  - Never render "groups were empty" as a finding about the data. Say the test named a label the column does not
    contain.
  - Let `linear_regression` dummy-code text covariates, or reject them at validation with that reason.

### B9. Sign convention for "reduce by X%"; bound check on signed values

- **Assertions**: Run B Herbicide D12 (unsupported) and A7.1 (correct, but only by chance).
- **Anchors**: receipts `R-03_Herbicide_2015_Environmental_Impact-T008-feb7807c47` and `...-T007-0c6a578df1`, plus
  `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`.
- **What is wrong**
  - p11 says surface-runoff change would "reduce atrazine's EIQ by 9% (from 22.8 to 20.8)". The test computed
    -8.77%, which is that reduction. The comparator called it `direction_reversed`. The PRE case (-40.35% for
    "decrease by 40%") was handled the same way.
  - The claim-level rationale correctly reads these as reductions and marks claim 7 Verified. The data-and-code
    "failed" list still states the opposite, so the dossier contradicts itself.
  - "Change by less than 3%" passed as `-2.63 < 3`. That check would also pass -50.
- **Pattern**: an unsigned magnitude in the text is compared with a signed computed change. Separately, a bound is
  applied to a signed value rather than to its size.
- **Fix**
  - Take the expected sign from the verb (reduce, decrease, fall, drop, lower), or compare sizes when the printed
    value is a size. The working tree's new `test_a_negative_change_matches_an_unsigned_decrease` targets this.
  - Apply "change by less than X%" to |change|.
  - Build the data-and-code lists from the same final comparison status as the claim verdicts, so a reversal the
    adjudicator rejected is not printed as a failed check.

### B2. Re-citation picks the first cell that prints the number

- **Assertion**: Run A Parsons D2 (wrong location).
- **Anchor**: `04_Parsons_2008_Glioblastoma:data/table_2_frequently_altered_genes.csv:L2`.
- **What is wrong**
  - The IDH1 value "11%" (12/105) was re-cited from the whole table to L2. L2 is the CDKN2A row: it contains
    `11/22` in another column.
  - The IDH1 row is L9. The compile warning says "re-cited ... to ...:L2, where it is printed".
- **Pattern**
  - `compiler/methodology.py` calls `reanchor_reported`, which uses `execution/tables.py` `cells_printing`.
  - `cells_printing` returns every cell holding the value (including a number inside text such as `11/22`), sorted by
    row. The first hit is taken, and the reported value's `group` ("IDH1 point mutations") is ignored.
- **Fix**
  - Among the hits, keep those whose row label or column header matches the reported value's `group` or `column`.
    `cell_labels` already gives both.
  - Prefer numeric cells to numbers embedded in text. When the hits stay ambiguous, keep the table-level anchor rather
    than citing a guessed row.

### B5. Boilerplate missing-information items cite pages that do not show the absence

- **Assertions** (weak): Run A Strittmatter M3 and M6, Parsons M3 and M6, Mathys M2; Run B Bratton M4 and M5,
  Herbicide M1 and M.L4, Saito M1.
- **Same pattern, wrong location**: Run A Meigs M2 cites p1 (the abstract). The GEE pooled logistic method it names
  is on p5, and the "Table 3 CSV contains only C statistics" part needs the CSV anchor.
- **What is wrong**
  - Generic items cite the claim's page plus lookup receipts. Examples: "Claim N could be checked only against printed
    or summary-level values ..." and "could only be inspected, not recomputed: the tests ... did not run".
  - The cited evidence shows what *was* checked, not what is missing.
  - Some are wrong in detail:
    - Parsons M3 says the tests did not run, but T005 ran (its binding was unassessable).
    - Saito M1 says the same; in fact every compiled test was rejected by validation.
    - Mathys M2 describes the workbook's structure but cites only the paper page.
- **Pattern**: an absence statement with no evidence of the absence, and a generic reason instead of the real one.
- **Fix**
  - For "not supplied", cite what shows the absence: the folder manifest or README file list, the data file anchors
    that were searched, or README lines.
  - State the actual reason from the receipts or the compile record, with the receipt as evidence: rejected by
    validation, `missing_data`, unassessable binding, `isolation_unavailable`.
  - Drop "did not run" when a cited receipt has status `ok`.

### B4. Collection-summary quotes chosen badly

- **Assertions** (weak): Run A collection FE2, FE6 and FE7.
- **Anchors**: `02_Cohen_2018_CancerSEEK:paper.pdf:p4`, `05_Mathys_2019_Alzheimers_Single_Cell:paper.pdf:p2` and
  `05_Mathys_2019_Alzheimers_Single_Cell:supplements/author_correction.pdf:p1`.
- **What is wrong**: the pages do support the assertions, but the quotes do not.
  - FE2 quotes the opening sentence of the conclusion, not the sentence about the missing independent test set.
  - FE6 quotes a sentence about clustering, not one about DEG counts.
  - FE7 quotes only the title of the correction notice.
- **Fix**: pick the quote sentence with the highest overlap with the assertion's content words and numbers. Require at
  least one shared content word or number, and never use a title line as the quote.

### B6. Printed values of the wrong role bound to a test; duplicate could-not-run entries

- **Assertions**: Run A Meigs D14 (weak), Meigs D10, Strittmatter D17, Parsons A3.L1 and D7; Run B Herbicide D8.
- **What is wrong**
  - Meigs T002 sums to 2434, and p6 prints "among the 2434 participants at risk". The binder attached the group
    counts 605, 1562 and 267 instead, and the dossier says which value it recomputes "cannot be told".
  - Parsons' binomial test was bound to "7" and "99", not to "P < 0.001".
  - Herbicide's P value 0.027 recomputes to 0.0268, but the correlation operator returns only rho.
  - A test that matched one binding (Meigs T001 = 255) is listed again under could-not-run for its other bindings.
- **Fix**
  - Bind printed values by role: a total to a sum test, and a P value to a test's P output (let `correlation` and
    `binomial_test` report P).
  - Do not emit could-not-run entries for a test that matched one of its bindings.
  - The working tree's `test_a_failed_bound_beside_a_matched_value_describes_another_quantity` covers part of this.

### B8. Bound comparisons written as matches; bound checked across scales

- **Assertions**: Run B Bratton A8.1 (weak) and Herbicide A3.L1.
- **What is wrong**
  - "T9010 recomputed 32.6, which matches the printed '50 nm'": the paper says "typically better than 50 nm".
  - One cell of ten checks a "typically" statement, and 4 of the 10 position SDs in that file exceed 50 nm.
  - Herbicide's 0.007 (a proportion) was checked against "< 1" with the 1 taken from "1%". It passes only because
    both readings agree.
- **Fix**
  - Write the relation ("is below the printed bound of 50 nm").
  - Normalise percent and proportion before any bound check.
  - For "typically" or "range" statements, check the whole set of values, not one cell.

### B7. Complement agreement filed as could-not-run

- **Assertion**: Run A Cohen D6.
- **What is wrong**: 7 of 812 controls are positive (0.86%), so specificity is 99.1%, which agrees with the printed
  ">99%". The dossier lists the test as could-not-run.
- **Fix**: compile the stated quantity (specificity) directly, or accept the complement when the test's description
  names it. The working tree's `test_a_proportion_whose_complement_matches_is_not_a_contradiction` is related.

### B11. Code quote cited at the whole file

- **Assertion**: Run B Saito P.L1.
- **Anchor**: `04_Saito_2026_Discount_Curves:code/numerical_examples.py`.
- **What is wrong**: the quoted lines are L12-L15, but the anchor is the whole file.
- **Fix**: resolve every quote in a text or code file to its line range before output; `evidence/quotes.py` already
  does this for text files.

### Other findings that affect verdicts (not citation defects)

- **O1. Saito: all 15 drafted tests rejected, so no Saito claim was tested.** Validation rejects any numeric-column
  test whose `qualifier_policy` is unset (`compiler/validation.py`, "qualifier_policy is required for numeric
  columns"). The supplied yield-curve files S01-S03 could have tested claim 1. Default the policy to
  `exclude_qualified` when the column has no qualified cells, instead of rejecting the test.
- **O2. Mathys claim 6 is Verified on 41 vs 40.** Table S6 really holds 41 distinct subpopulation labels: I counted
  41, with no header row or blank cell counted. 41 vs the printed 40 is a real count discrepancy. An integer count
  should need an exact match; "close to" makes sense only for rounded quantities.
- **O3. Herbicide claim 7.** The rationale is right but contradicts the dossier's own data-and-code "failed" list
  (see B9).

## Verdict spot-check

| Run | Paper | Claim | Verdict | Follows from cited checks? | Why |
|---|---|---|---|---|---|
| A | Meigs | 3 | Verified | Yes | Three lookups in the Table 3 CSV match the values printed on p1 |
| A | Meigs | 7 | Contradicted | **No** | Rests on T003-T005, whose denominator is one row (B1); the true shares match p6 |
| A | Cohen | 1 | Verified | Yes | Median per-type positive rate 0.7047 recomputed from Table S4; p1 prints 70% |
| A | Strittmatter | 3 | Contradicted | Yes, with caveat | Z recomputes to 4.855 vs the printed 2.44. The printed SEs also give about 5.1. The paper does not print its Z formula |
| A | Parsons | 5 | Verified | Yes | All literals found on their pages; 3.3%, 993, 47 and 1.51 recomputed |
| A | Mathys | 6 | Verified | Questionable | 41 subpopulations vs 40 printed (O2) |
| B | Iwasaki | 1 | Contradicted | **No** | Column offset: 0.6769 is the paper's TD2 value (Table 3, p6), compared with TD1's 0.527 (B12) |
| B | Iwasaki | 5 | Contradicted | **No** | Same receipt and offset (B12) |
| B | Herbicide | 7 | Verified | Yes | Rationale reads both changes as reductions; the data-and-code list disagrees (B9) |
| B | Bratton | 8 | Verified | Partly | One cell of ten checks a "typically better than 50 nm" claim (B8) |
| B | Saito | 1 | Cannot be assessed | Label defensible, rationale false | Rationale says p17 lacks the values; p17 prints them (B10). Tests were rejected (O1) |
| B | Wollner | 7 | Cannot be assessed | Yes | Only descriptive means were compared; the condition coefficients were not |

## Results in detail

**By section** (both runs)

| Section | n | Correct | Weak | Wrong location | Unsupported |
|---|---|---|---|---|---|
| Claim verdict assertions | 32 | 28 | 2 | 0 | 2 |
| Documented problems | 19 | 14 | 0 | 0 | 5 |
| Data-and-code findings | 28 | 23 | 1 | 1 | 3 |
| Missing information | 21 | 6 | 12 | 1 | 2 |
| Collection summaries | 15 | 8 | 5 | 0 | 2 |

Missing-information items are the weakest section: 12 of 21 have weak support (B5). Documented problems carry the
most unsupported assertions: 5 of 19, all from failed checks that were themselves broken (B1, B3, B10, B12).

**By paper**

| Run | Paper | n | Correct | Weak | Wrong location | Unsupported |
|---|---|---|---|---|---|---|
| A | 01 Meigs | 10 | 5 | 2 | 1 | 2 |
| A | 02 Cohen | 10 | 10 | 0 | 0 | 0 |
| A | 03 Strittmatter | 10 | 8 | 2 | 0 | 0 |
| A | 04 Parsons | 10 | 7 | 2 | 1 | 0 |
| A | 05 Mathys | 10 | 9 | 1 | 0 | 0 |
| A | Collection summary | 7 | 4 | 3 | 0 | 0 |
| B | 01 Wollner | 10 | 9 | 0 | 0 | 1 |
| B | 02 Bratton | 10 | 7 | 3 | 0 | 0 |
| B | 03 Herbicide | 10 | 7 | 2 | 0 | 1 |
| B | 04 Saito | 10 | 4 | 2 | 0 | 4 |
| B | 05 Iwasaki | 10 | 5 | 1 | 0 | 4 |
| B | Collection summary | 8 | 4 | 2 | 0 | 2 |

**Census of all assertions** (not sampled; existence and quote placement only)

| | Run A | Run B |
|---|---|---|
| Assertions | 256 | 241 |
| Anchors: PDF page / CSV-text line / whole file / receipt | 218 / 18 / 0 / 235 | 195 / 0 / 6 / 233 |
| Anchors that do not resolve | 0 | 0 |
| Quotes found at a cited location | 44 of 44 | 35 of 35 |

What the receipts cite matters as much as the receipts themselves. 468 of the 905 anchors are execution receipts;
every receipt I sampled exists, and its computed value reproduces from its inputs. The defects lie in what the tests
compute (B1, B3, B12) and in how a result is compared and worded (B6-B9), not in the receipts.

## Method

**Independence.**

- **PDF text**: pypdfium2 (`get_text_bounded`), page numbers 1-based, matching the `pN` anchors.
- **Spreadsheets**: python-calamine with `skip_empty_area=False` (including `.xls`).
- **CSV and text files**: the `csv` module and raw line reads, 1-based with the header on L1, matching `LN` anchors.
- **Recomputation**: numpy and scipy.
- **Not used**: the project's resolver and models (`reviewer.evidence`, `reviewer.linker`). I read the project's run
  artifacts (dossiers, compiled tests, receipts) only to learn what each assertion claims and which inputs a receipt
  used.
- **Scripts**: kept outside the repository. No paper text or data was written to disk.

**Checks per assertion.**

1. Every cited location exists: page in range, line in range, file present, receipt present in the run's execution
   record.
2. The quote, and every number in the assertion, appear at a cited location. For text quotes the match is on letters
   and digits only, ignoring layout and hyphenation; I also searched all pages to find quotes cited at the wrong page.
   For receipts, I recomputed the value from the receipt's input cells or literals and checked that each literal is
   printed on its anchored page.
3. Entailment, by hand: does the located content support what the assertion says?

**Classes.**

- **Correct**: all three checks pass.
- **Correct location, weak support**: the location is right but only partly backs the assertion. Examples: an absence
  claim citing a page that does not show the absence; a quote that does not carry the asserted content; a bound
  written as a match.
- **Wrong location**: the right content exists, but elsewhere.
- **Unsupported**: the location exists but does not back the assertion. In this sample, every such case is one where
  the cited data or page contradicts the assertion.
- **Fabricated**: the location or quote does not exist.

A run log that is literally true counts as correct even when the test behind it was badly built, for example
"T012 ran, but ... n_a=0". The bug column records the cause. An assertion that turns a broken test into a statement
about the paper or the data counts as unsupported.

**Sample design.**

- **Per dossier**, a seeded random draw (seed 20261209):
  - 3 claim-verdict assertions;
  - 2 documented problems;
  - 3 data-and-code findings, including one failed and one could-not-run finding when the dossier has them;
  - 2 missing-information items;
  - topped up to 10 from the remaining assertions.
- **Collection summaries**: all their items (7 in Run A, 8 in Run B).
- **Total**: 115 assertions. 100 come from the 10 dossiers. Each section has at least 15 sampled assertions.

**Limits.**

- One auditor. The line between "correct" and "weak support" is a judgment call; the appendix gives the reason for
  each call.
- The censuses cover existence and quote placement only. Entailment was checked only in the sample.
- The runs predate edits made to `src/` after 03:30, so some bugs may already be fixed.

## Appendix: per-assertion log

The text in the last column is mine. Quotes from the papers are under 15 words.

| Run | Paper | Section | ID | Class | Bug | What I found |
|---|---|---|---|---|---|---|
| A | Meigs | claim | A8.L1 | correct |  | T001 sum of CSV col D = 41+169+45 = 255, matches p5 total |
| A | Meigs | claim | A1.L1 | correct |  | README L9 says participant-level data are controlled access |
| A | Meigs | claim | A5.3 | correct |  | CSV row 'Clinical risk factors' p=0.49; p1 prints 0.49 |
| A | Meigs | problem | P1 | correct |  | quote on p6 verbatim; 2434 vs 2377 cohorts |
| A | Meigs | problem | P7 | unsupported | B1 | T005 divides high-group n by low-group n (267/605=44.13); 267/2434=11.0% matches print; recheck record names the defect yet outcome=method_correct |
| A | Meigs | d&c failed | D17 | unsupported | B1 | T003 total_n bound to same row as low_n -> 605/605=100; 605/2434=24.9% matches print |
| A | Meigs | d&c not run | D14 | weak support | B6 | T002 sum 2434 correct; p6 prints 2434 but binder attached 605/1562/267 instead, so 'cannot be told' is wrong |
| A | Meigs | d&c not run | D10 | correct | B6 | numbers right; same test already matched 255 and is listed again as could-not-run for its other bindings |
| A | Meigs | missing info | M.L1 | weak support |  | cites receipt T001 instead of the CSV table anchor it describes |
| A | Meigs | missing info | M2 | wrong location | B5 | cites p1 (abstract); GEE pooled logistic regression is on p5, the Table 3 CSV content is in data/table_3 (not cited) |
| A | Cohen | claim | A2.2 | correct |  | 812 'Normal' rows in Table S4; p1 prints '7 of 812' |
| A | Cohen | claim | A3.1 | correct |  | median stage-II per-type rate 0.7287 recomputed; p3 prints 73% |
| A | Cohen | claim | A1.1 | correct |  | median per-type rate 0.7047 recomputed; p1 prints 70% |
| A | Cohen | problem | P1 | correct |  | quote verbatim on p4 |
| A | Cohen | problem | P4 | correct |  | quote verbatim on p4 |
| A | Cohen | d&c not run | D6 | correct | B7 | 7/812 controls positive recomputed; complement 99.1% agrees with '>99%' yet filed as could-not-run |
| A | Cohen | d&c verified | D16 | correct |  | Table S7 138 Present of 153; p3 prints 138 (90%) |
| A | Cohen | d&c verified | D13 | correct |  | Table S8 has 626 patient rows; p3 prints 626 |
| A | Cohen | missing info | M1 | correct |  | p4 states weighted 55% with no weights |
| A | Cohen | missing info | M2 | correct |  | p4 states <$500 cost and 360,000 deaths with no supplied basis |
| A | Strittmatter | claim | A7.L1 | correct |  | README L9 verbatim |
| A | Strittmatter | claim | A6.1 | correct |  | CSV C3 = 0.16; p3 prints 0.16 and 91 controls |
| A | Strittmatter | claim | A3.3 | correct |  | same lookup, p1 prints 0.16 |
| A | Strittmatter | problem | P4 | correct |  | README L9 verbatim; only summary transcriptions supplied |
| A | Strittmatter | problem | P5 | correct |  | recomputed Z = 0.34/sqrt(0.25/60+0.1344/182) = 4.855 from CSV cells; p1 prints Z = 2.44 (printed SEs also give ~5.1) |
| A | Strittmatter | d&c failed | D6 | correct |  | same receipt as P5 |
| A | Strittmatter | d&c not run | D17 | correct | B6 | T009 sum 0.10+0.73+0.16 = 0.99 from Table 1 CSV; p4 prints the three values |
| A | Strittmatter | d&c verified | D4 | correct |  | CSV C3 = 0.16; p3 prints 0.16 |
| A | Strittmatter | missing info | M6 | weak support | B5 | boilerplate 'only summary-level' item; cites lookup receipts and p3, none of which shows the absence (README L9 would) |
| A | Strittmatter | missing info | M3 | weak support | B5 | same boilerplate pattern, cites p1 + receipts |
| A | Parsons | claim | A3.L1 | correct | B6 | binomial k=5,n=6,p=7/99 recomputed ~1.0e-5; p4 prints 5 of 6 vs 7 of 99; binder tied it to '7' and '99' instead of 'P < 0.001' |
| A | Parsons | claim | A5.L1 | correct |  | all literals found on their pages (685, 20,661, 993, 21, 22 on p2; 622..245 and 689,071,123 on p8); 3.3%, 993, 47, 1.51 recomputed |
| A | Parsons | claim | A8.2 | correct |  | CSV L3 is the TP53 row (37/105, 35) |
| A | Parsons | problem | P.L1 | correct |  | quote on p2; paraphrase matches adjacent sentence on same page |
| A | Parsons | problem | P.L2 | correct |  | quote verbatim on p5 |
| A | Parsons | d&c not run | D7 | correct | B6 | CSV mutant row 3.8; p7 prints 'n = 11' across a line break |
| A | Parsons | d&c verified | D8 | correct |  | CSV wild-type 1.1; p4 prints 1.1 |
| A | Parsons | d&c verified | D2 | wrong location | B2 | cites table_2 CSV L2 (CDKN2A row, contains '11/22'); IDH1 12/105 11% is L9 |
| A | Parsons | missing info | M6 | weak support | B5 | boilerplate; cites p3 + rate receipt, neither shows the absence |
| A | Parsons | missing info | M3 | weak support | B5 | says tests 'did not run'; T005 did run (unassessable binding); cites only claim page p4 |
| A | Mathys | claim | A6.1 | correct |  | 41 distinct subpopulation labels in S6 (no header/blank counted); p5 prints 40 (verdict issue: integer count off by one treated as tolerance match) |
| A | Mathys | claim | A3.1 | correct |  | Ex sheet: 565 of 756 DEGs (col I True) have FC<0 = 0.7474; p2 prints 75% |
| A | Mathys | claim | A7.6 | correct |  | S8 row 'amyloid.1' is cell.type In; male median 0.1051; p5 prints 0.1 for male inhibitory |
| A | Mathys | problem | P5 | correct |  | quote verbatim on p3 |
| A | Mathys | problem | P4 | correct |  | quote verbatim on p7 |
| A | Mathys | d&c not run | D13 | correct |  | Ex!Y2 holds 'late.pathology.mean' (a label, so an erratum_check on it cannot run) |
| A | Mathys | d&c verified | D12 | correct |  | p20 prints 252 + 147 female and n = 399 |
| A | Mathys | d&c verified | D7 | correct |  | S8 'amyloid' (Ex) female median -0.2728; p5 prints -0.272 |
| A | Mathys | missing info | M5 | correct |  | erratum quote verbatim on correction p1 |
| A | Mathys | missing info | M2 | weak support | B5 | statement about workbook structure (six sheets, no combined table) cites only claim page p2, not the workbook |
| A | collection | summary | ST1 | correct |  | Strittmatter p1 title; Mathys p1 states single-nucleus prefrontal-cortex transcriptomes |
| A | collection | summary | FE1 | correct |  | README L9 verbatim |
| A | collection | summary | FE2 | weak support | B4 | p4 does support (no independent test set; weighted 55%), but the quote chosen is the unrelated opening sentence of p4's conclusion |
| A | collection | summary | FE3 | correct |  | README L9 + p3 (Z statistic, one patient per family) |
| A | collection | summary | FE5 | correct |  | quote verbatim on p2, states the classification confound |
| A | collection | summary | FE6 | weak support | B4 | quote (collapsing pre-clusters into 8 cell types, p2) says nothing about DEG counts or a missing combined table |
| A | collection | summary | FE7 | weak support | B4 | right page (correction notice states Supp Table 2 labels were reversed) but the quote is only the notice title |
| B | Wollner | claim | A3.1 | correct |  | OLS slope at ideanr==1 recomputed -0.4914; p8 prints -0.541; withdrawal reason accurate |
| B | Wollner | claim | A7.5 | correct |  | mean novelty 3.2080 (830 rows) and 3.1706 (215 participants) recomputed; p7 prints 3.171 |
| B | Wollner | claim | A7.2 | correct |  | mean of mean_novelty 3.3016 recomputed; p7 prints 3.291 |
| B | Wollner | problem | P5 | correct |  | quote verbatim on p13 |
| B | Wollner | problem | P.L3 | unsupported | B3 | within_subject.csv has all three conditions ('anonymous' 767, 'selektively-anonymous' 742, 'not-anonymous' 716 rows); tests asked for labels 'mixed'/'non-anonymous' that do not exist |
| B | Wollner | d&c not run | D23 | correct | B3 | condition column is text labels; operator cannot dummy-code a categorical covariate |
| B | Wollner | d&c not run | D13 | correct | B3 | true as a run log, but n_a=0 is a label mismatch ('mixed' vs 'mixed-anonymous', 83 participants) |
| B | Wollner | d&c not run | D12 | correct | B3 | same label mismatch; p7 prints 0.355 |
| B | Wollner | missing info | M3 | correct |  | cited receipts T9015/T9016 are missing_data runs |
| B | Wollner | missing info | M7 | correct |  | T016 OLS -0.2441 recomputed; p9 prints -0.347 |
| B | Bratton | claim | A8.1 | weak support | B8 | S06!B3 = 0.0326 um (Brenner, 48 nm) = 32.6 nm; p8 says 'typically better than 50 nm'; text says 32.6 'matches' 50 (bound relation dropped) and one cell of ten checks a 'typically' claim (4 of the 10 SDs exceed 50 nm) |
| B | Bratton | claim | A7.2 | correct |  | S12!B3 = 0.0568 um (48/210 pair) = 56.8; p9 prints '136 nm ± 57 nm' |
| B | Bratton | claim | A1.2 | correct |  | through-origin slope over the 3 numeric rows of S05 = 0.5683; p1/p4 print 0.57 (test description says four pairs; one row is N/A) |
| B | Bratton | problem | P1 | correct |  | quote verbatim on p1 |
| B | Bratton | d&c not run | D14 | correct |  | S06!B2 is the diameter 48 (nm) -> 48000; recheck reason accurate, replaced by T9010 |
| B | Bratton | d&c verified | D4 | correct |  | 1.33/1.51 = 0.8808; both literals on p1 |
| B | Bratton | d&c verified | D12 | correct |  | (210-48)/2/1000/(0.1357+0.0568) = 0.4208 from S12 row 3; p9 prints 0.4 |
| B | Bratton | missing info | M4 | weak support | B5 | boilerplate; cites p9 + lookup receipts, none shows the absence |
| B | Bratton | missing info | M5 | weak support | B5 | boilerplate; cites p8 + T9010 |
| B | Bratton | claim | A7.3 | correct |  | (210-48)/2/1000/0.1357 = 0.5969 from S12 row 3; p9 prints 0.6 |
| B | Herbicide | claim | A3.L1 | correct | B8 | 0.001 + 0.006 from the p8 table = 0.007 (0.7%); p1 prints 'less than 1%' (bound check compares a proportion with 1, passes only by luck of scale) |
| B | Herbicide | claim | A2.1 | correct |  | Spearman(EIQvalue, FieldEIQ) on beckie.csv = 0.4181 (P = 0.0268) recomputed; p9 prints 0.42 |
| B | Herbicide | claim | A7.1 | correct | B9 | (22.2-22.8)/22.8 = -2.63%; p11 'change by less than 3%'; correct, but the bound check would also pass any negative value |
| B | Herbicide | problem | P.L2 | correct |  | quote verbatim on p5 |
| B | Herbicide | problem | P6 | correct |  | quote verbatim on p11 |
| B | Herbicide | d&c failed | D12 | unsupported | B9 | p11 says 'reduce atrazine's EIQ by 9% (from 22.8 to 20.8)'; -8.77% is that reduction, not the opposite direction |
| B | Herbicide | d&c not run | D6 | correct |  | filtered rho 0.1414 and unfiltered rho 0.1722 (n=119) recomputed; p9 prints 0.17 and P = 0.061 |
| B | Herbicide | d&c not run | D8 | correct | B6 | true as a run log; 0.027 is the P value, which recomputes to 0.0268 and could have been checked |
| B | Herbicide | missing info | M1 | weak support | B5 | boilerplate; cites p1 + a receipt built from printed p8 values |
| B | Herbicide | missing info | M.L4 | weak support | B5 | cites three receipts that only re-use the printed EIQs; none shows what is or is not supplied |
| B | Saito | claim | A5.L1 | correct |  | p20 prints '100-year discount rate 3.71% 3.73% 3.69%' (Table 3) |
| B | Saito | claim | A7.L1 | weak support | B10 | meta-statement about 'the p1 excerpt'; quote is the citation line; true that p1 has no numeric result |
| B | Saito | claim | A1.L1 | unsupported | B10 | says p17 lacks the 100-year rates; p17 prints 4.6% / 3.7% / 7.3% (char 2161 of the 2539-char index excerpt); adjudicator saw only the first 350 chars |
| B | Saito | problem | P.L1 | unsupported | B10, B11 | says code has 'only parameter initialization, no scenario-specific beta or table outputs'; full file (210 lines) sets ybeta = 0.01 + 0.045 (L42-44) and writes a CSV (L202); anchor is the whole file, not L12-L15 |
| B | Saito | problem | P4 | correct |  | quote verbatim on p16 |
| B | Saito | d&c not run | D1 | correct |  | CODE001 receipt cannot_run / isolation_unavailable |
| B | Saito | missing info | M.L2 | correct | B10 | p20 Table 4 prints 0.093 and 26.5; but an item asserting presence is filed under missing information |
| B | Saito | missing info | M1 | weak support | B5 | 'tests did not run'; actually every compiled test was rejected by validation (qualifier_policy missing), not shown by p17 |
| B | Saito | claim | A2.L1 | unsupported | B10 | says p17 lacks the quoted prices; p17 prints 'increases from 0.093 to 0.165 ... from 26.5 to 34.7' |
| B | Saito | missing info | M.L3 | unsupported | B10 | p17 does print the mortality rates, but also the claim's values, so 'rather than the quoted values' is false |
| B | Iwasaki | claim | A3.L1 | correct |  | quote verbatim on p5 |
| B | Iwasaki | claim | A4.2 | correct |  | mean Time over 151 rows = 13.6528; p2 prints 13.65 |
| B | Iwasaki | claim | A2.2 | correct |  | ten Miyashiro MSE literals on p4 average 0.00287; p4 prints mean 0.0029 |
| B | Iwasaki | problem | P8 | unsupported | B12 | CSV columns are App,TD1..TD9 for the paper's TD1..TD10; CSV 'TD1' adj R2 = 0.6769 equals the paper's TD2 value (p6 Table 3 'Scaled' prints 0.677); compared with TD1's 0.527 |
| B | Iwasaki | problem | P7 | unsupported | B12 | same receipt and offset as P8 |
| B | Iwasaki | d&c failed | D2 | unsupported | B12 | same receipt and offset; App column gives adj R2 0.5365 (p6 prints 0.536 for TD1) |
| B | Iwasaki | d&c not run | D13 | correct |  | CODE001 receipt cannot_run / isolation_unavailable |
| B | Iwasaki | d&c verified | D8 | correct |  | same as A4.2 |
| B | Iwasaki | missing info | M.L3 | weak support |  | true that the check only averaged; but the ten individual values are printed on p6 and are the receipt's own inputs |
| B | Iwasaki | missing info | M.L2 | unsupported | B12 | says other R2 values have no supplied data; observations.csv holds every touchdown column, all ten R2 recompute |
| B | collection | summary | FE1 | unsupported | B3 | both CSVs already hold all three conditions under other labels; the cited receipts failed on label mismatch and on an un-dummy-coded text column |
| B | collection | summary | FE2 | weak support |  | p8 confirms no formal mediation test; but cited p6 already prints ICC reliability values for each sample |
| B | collection | summary | FE3 | correct |  | p5 prints the xz-slice estimates (e.g. 0.52 ± 0.04) without fitted outputs |
| B | collection | summary | FE4 | correct |  | p1 'significantly smaller than the simple n2/n1 approximation' with no test |
| B | collection | summary | FE5 | correct |  | p7 prints simulated medians 34/60 and relative influences; CODE002 is simulation_sensitivity.R, not run |
| B | collection | summary | FE6 | correct |  | p10: 4 herbicides have P = 1.9, 'unclear how that value was derived'; p11 atrazine example |
| B | collection | summary | FE7 | unsupported | B10 | numerical_examples.py is a runnable 210-line script that sets ybeta values and writes a CSV (L202); it was not run only because Docker is absent |
| B | collection | summary | FE8 | weak support |  | p16 statement is unquantified in the text, but supplied S01-S03 yield curves quantify it (compiled tests on them were rejected) |
