# Review dossier: 05_Iwasaki_2022_Hurdles

**Title:** New predictive model of the touchdown times in a high level 110 m hurdles

## Verdict matrix

| Claim | Verdict | Verification scope | Claim location |
|---|---|---|---|
| 1 | Verified | summary-level arithmetic | `05_Iwasaki_2022_Hurdles:paper.pdf:p1` |
| 2 | Verified | summary-level arithmetic | `05_Iwasaki_2022_Hurdles:paper.pdf:p5` |
| 3 | Verified | raw-data reproduction | `05_Iwasaki_2022_Hurdles:paper.pdf:p2` |
| 4 | Verified | raw-data reproduction | `05_Iwasaki_2022_Hurdles:paper.pdf:p4` |
| 5 | Cannot be assessed | not assessable | `05_Iwasaki_2022_Hurdles:paper.pdf:p6` |
| 6 | Verified | summary-level arithmetic | `05_Iwasaki_2022_Hurdles:paper.pdf:p5` |
| 7 | Cannot be assessed | static inspection only | `05_Iwasaki_2022_Hurdles:paper.pdf:p5` |

**Citation check.** 109 statements were checked before this was written. Every statement kept passed the deterministic check (the cited page, cell, line or receipt exists, and its quote and numbers appear there); statements written by the model also passed an entailment check (does the cited evidence support the statement?). 9 failed a check; in response 1 was repaired with a new citation; 7 were removed; 1 passage was rewritten from the computation receipts.

## Summary

New predictive model of the touchdown times in a high level 110 m hurdles. The paper claims: The proposed LOOCV-based touchdown-time equations show better agreement and generalization than the existing Miyashiro et al. equations, with higher R2 and lower MSE and MAE across all ten hurdles. The mean MSE and mean MAE across the ten touchdown times were significantly lower for the present model than for the Miyashiro model. After excluding a few races with abrupt touchdown-time changes, 151 elite 110 m hurdles race samples were analysed, with a mean race time of 13.65 s (SD 0.33 s) ranging from 12.91 s to 14.47 s. A statistically significant linear regression of touchdown time on race time was obtained at every one of the ten hurdles. In both models the coefficient of determination was relatively lower in the first two touchdown times and then increased consistently up to the tenth ...

## Main claims

1. The proposed LOOCV-based touchdown-time equations show better agreement and generalization than the existing Miyashiro et al. equations, with higher R2 and lower MSE and MAE across all ten hurdles. [`05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
2. The mean MSE and mean MAE across the ten touchdown times were significantly lower for the present model than for the Miyashiro model. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
3. After excluding a few races with abrupt touchdown-time changes, 151 elite 110 m hurdles race samples were analysed, with a mean race time of 13.65 s (SD 0.33 s) ranging from 12.91 s to 14.47 s. [`05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
4. A statistically significant linear regression of touchdown time on race time was obtained at every one of the ten hurdles. [`05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
5. In both models the coefficient of determination was relatively lower in the first two touchdown times and then increased consistently up to the tenth hurdle. [`05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
6. The unscaled MSE rose to a maximum at TD6 and then fell towards TD10, whereas after z-score standardisation of each touchdown time the MSE decreased linearly from TD1 to TD10. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
7. Using net touchdown times (reaction time removed) improved the goodness of fit only at the first hurdle and not at the later hurdles. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]

## Evidence check

### Claim 1: Verified (summary-level arithmetic)

The range endpoints quoted for both models were recomputed from the ten printed per-hurdle values in Table 1 and reproduce: present-study R2 0.527-0.981, MSE 0.0015-0.0028, MAE 0.019-0.033, and Miyashiro R2 0.481-0.979, MSE 0.0017-0.0039, MAE up to 0.063. The lower end of the Miyashiro MAE range (0.034) could not be compared, because that check took the printed value as its input and returned a different quantity, so that single endpoint remains unchecked. The printed standard deviation of the Miyashiro R2 values (0.160) does not reproduce from the ten printed values (0.1583); this number sits beside the claim rather than in its statement, so it is a reporting discrepancy rather than evidence against the comparison. The per-hurdle pairwise ordering across all ten hurdles was not recomputed; only the range endpoints were.

- T101 (Smallest of the ten printed present-study adjusted R2 values in Table 1, i.e. the lower end of the stated R2 range.) recomputed 0.527, which matches the printed '0.527'. [`R-05_Iwasaki_2022_Hurdles-T101-30e21a62dd`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T102 (Largest of the ten printed present-study adjusted R2 values in Table 1, i.e. the upper end of the stated R2 range.) recomputed 0.981, which matches the printed '0.981'. [`R-05_Iwasaki_2022_Hurdles-T102-e1160e752e`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T103 (Smallest of the ten printed present-study MSE values in Table 1, i.e. the lower end of the stated MSE range.) recomputed 0.0015, which matches the printed '0.0015'. [`R-05_Iwasaki_2022_Hurdles-T103-844454c59d`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T104 (Largest of the ten printed present-study MSE values in Table 1, i.e. the upper end of the stated MSE range.) recomputed 0.0028, which matches the printed '0.0028'. [`R-05_Iwasaki_2022_Hurdles-T104-d14ca71343`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T105 (Smallest of the ten printed present-study MAE values in Table 1, i.e. the lower end of the stated MAE range.) recomputed 0.019, which matches the printed '0.019'. [`R-05_Iwasaki_2022_Hurdles-T105-13036e87ec`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T106 (Largest of the ten printed present-study MAE values in Table 1, i.e. the upper end of the stated MAE range.) recomputed 0.033, which matches the printed '0.033'. [`R-05_Iwasaki_2022_Hurdles-T106-703a15f503`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T107 (Smallest of the ten printed Miyashiro-model adjusted R2 values in Table 1, i.e. the lower end of the stated R2 range.) recomputed 0.481, which matches the printed '0.481'. [`R-05_Iwasaki_2022_Hurdles-T107-b20e2f83e4`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T108 (Largest of the ten printed Miyashiro-model adjusted R2 values in Table 1, i.e. the upper end of the stated R2 range.) recomputed 0.979, which matches the printed '0.979'. [`R-05_Iwasaki_2022_Hurdles-T108-b1b6b1181c`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T109 (Smallest of the ten printed Miyashiro-model MSE values in Table 1, i.e. the lower end of the stated MSE range.) recomputed 0.0017, which matches the printed '0.0017'. [`R-05_Iwasaki_2022_Hurdles-T109-48d6d37264`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T110 (Largest of the ten printed Miyashiro-model MSE values in Table 1, i.e. the upper end of the stated MSE range.) recomputed 0.0039, which matches the printed '0.0039'. [`R-05_Iwasaki_2022_Hurdles-T110-380c452f21`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T112 (Largest of the ten printed Miyashiro-model MAE values in Table 1, i.e. the upper end of the stated MAE range.) recomputed 0.063, which matches the printed '0.063'. [`R-05_Iwasaki_2022_Hurdles-T112-297bc68efb`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T006 (Arithmetic mean of the ten printed present-study R2 values in Table 1.) recomputed 0.8461, which matches the printed '0.846'. [`R-05_Iwasaki_2022_Hurdles-T006-c60d908f8f`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T012 (Population standard deviation of the ten printed present-study R2 values about their printed mean.) recomputed 0.1406, which matches the printed '0.141'. [`R-05_Iwasaki_2022_Hurdles-T012-3b694640c1`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T009 (Arithmetic mean of the ten printed Miyashiro R2 values in Table 1.) recomputed 0.8099, which matches the printed '0.810'. [`R-05_Iwasaki_2022_Hurdles-T009-43d09f9ad0`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T018 (Population standard deviation of the ten printed Miyashiro R2 values about their printed mean.) recomputed 0.1583, which does not match the printed '0.160'. A blind re-check, made without the printed value, found that the test follows the paper's described method. [`R-05_Iwasaki_2022_Hurdles-T018-90bb43ad95`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- The lower end of the Miyashiro MAE range (0.034) could not be compared: the check used the printed value as an input and computed a different quantity (0.031), so this endpoint stays unchecked. [`R-05_Iwasaki_2022_Hurdles-T111-779edec094`]
- The standard deviation printed for the Miyashiro R2 values is 0.160, while the ten printed per-hurdle values give 0.1583. [`R-05_Iwasaki_2022_Hurdles-T018-90bb43ad95`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
  > "Mean (SD) 0.846 (0.141) 0.810 (0.160)"
- Tests: T006, T009, T012, T018, T101, T102, T103, T104, T105, T106, T107, T108, T109, T110, T111, T112

### Claim 2: Verified (summary-level arithmetic)

The mean MSE and mean MAE of both models were recomputed from the ten printed per-hurdle values in Table 1 and match the printed means (present 0.0022 and 0.028; Miyashiro 0.0029 and 0.048), with the accompanying standard deviations also matching. The direction of the comparison is therefore supported by the recomputed means. The reported significance levels (p = 0.035 for MSE and p < 0.001 for MAE) were not recomputed, since the supplied files contain no per-race prediction errors from which the paired tests could be rebuilt.

- T007 (Arithmetic mean of the ten printed present-study MSE values in Table 1.) recomputed 0.00223, which matches the printed '0.0022'. [`R-05_Iwasaki_2022_Hurdles-T007-078a12ac2f`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T113 (Population standard deviation (np.std, ddof=0) of the ten printed present-study MSE values in Table 1.) recomputed 0.000431, which matches the printed '0.0004'. [`R-05_Iwasaki_2022_Hurdles-T113-2c97a044e4`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T010 (Arithmetic mean of the ten printed Miyashiro MSE values in Table 1.) recomputed 0.00287, which matches the printed '0.0029'. [`R-05_Iwasaki_2022_Hurdles-T010-60e74e5b7a`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T114 (Population standard deviation (np.std, ddof=0) of the ten printed Miyashiro-model MSE values in Table 1.) recomputed 0.000724, which matches the printed '0.0007'. [`R-05_Iwasaki_2022_Hurdles-T114-6f81679e53`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T008 (Arithmetic mean of the ten printed present-study MAE values in Table 1.) recomputed 0.0283, which matches the printed '0.028'. [`R-05_Iwasaki_2022_Hurdles-T008-434b3375e7`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T115 (Population standard deviation (np.std, ddof=0) of the ten printed present-study MAE values in Table 1.) recomputed 0.003689, which matches the printed '0.004'. [`R-05_Iwasaki_2022_Hurdles-T115-b6bfe8b58e`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T011 (Arithmetic mean of the ten printed Miyashiro MAE values in Table 1.) recomputed 0.0478, which matches the printed '0.048'. [`R-05_Iwasaki_2022_Hurdles-T011-74d64d013d`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T013 (Population standard deviation of the ten printed Miyashiro MAE values about their printed mean.) recomputed 0.0108, which matches the printed '0.011'. [`R-05_Iwasaki_2022_Hurdles-T013-65eb7cc525`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- The mean MSE and mean MAE of both models were recomputed from the ten printed per-hurdle values and match the printed means. [`R-05_Iwasaki_2022_Hurdles-T007-078a12ac2f`, `R-05_Iwasaki_2022_Hurdles-T010-60e74e5b7a`, `R-05_Iwasaki_2022_Hurdles-T008-434b3375e7`, `R-05_Iwasaki_2022_Hurdles-T011-74d64d013d`]
- The standard deviations printed beside those means also reproduce from the ten per-hurdle values. [`R-05_Iwasaki_2022_Hurdles-T113-2c97a044e4`, `R-05_Iwasaki_2022_Hurdles-T114-6f81679e53`, `R-05_Iwasaki_2022_Hurdles-T115-b6bfe8b58e`, `R-05_Iwasaki_2022_Hurdles-T013-65eb7cc525`]
- The significance of the mean differences is reported as p = 0.035 for MSE and p < 0.001 for MAE; these test statistics were not recomputed. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
  > "Of these variables, the mean values of MSE (p = 0.035) and MAE (p < 0.001) were significantly lower in the model of the present study than those in the model of Miyashiro et al. [15]."
- Tests: T007, T008, T010, T011, T013, T113, T114, T115

### Claim 3: Verified (raw-data reproduction)

The supplied observations table holds 151 analysed race rows, and the race-time mean (13.65 s), standard deviation (0.33 s), minimum (12.91 s) and maximum (14.47 s) recomputed over those rows all match the printed values. The numbers 154 (samples initially obtained) and 110 (metres) are descriptive context rather than the claim's central result and were not recomputed.

- T001 (Counts the analysed race rows present in the supplied observations table.) recomputed 151, which matches the printed '151'. [`R-05_Iwasaki_2022_Hurdles-T001-e09be664a9`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T002 (Mean race time over all rows of the supplied data.) recomputed 13.65, which matches the printed '13.65'. [`R-05_Iwasaki_2022_Hurdles-T002-1eb3ca40dc`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T003 (Standard deviation of race time over all rows of the supplied data.) recomputed 0.3305, which matches the printed '0.33'. [`R-05_Iwasaki_2022_Hurdles-T003-fc3654f299`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T004 (Minimum race time in the supplied data.) recomputed 12.91, which matches the printed '12.91'. [`R-05_Iwasaki_2022_Hurdles-T004-badecaa800`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T005 (Maximum race time in the supplied data.) recomputed 14.47, which matches the printed '14.47'. [`R-05_Iwasaki_2022_Hurdles-T005-47c3d9aee0`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- The paper describes starting from 154 samples and excluding races with abrupt touchdown-time changes, leaving the analysed set. [`05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
  > "We obtained 154 data samples from seven previous studies [5, 13, 14, 19, 20]."
- Tests: T001, T002, T003, T004, T005

### Claim 4: Verified (raw-data reproduction)

The regression of the first touchdown time on race time was recomputed over all supplied rows and yields a slope p-value of 1.33e-38, far below the stated 0.05 bound, so the significance statement holds for that hurdle. The regressions at the remaining nine hurdles were not recomputed, so the 'at each touchdown time' part of the claim rests on the paper's printed statement for those hurdles.

- T014 (OLS slope p-value for the first touchdown time regressed on race time over all supplied rows.) recomputed 1.33e-38, which is within the printed bound '0.05'. [`R-05_Iwasaki_2022_Hurdles-T014-46265d4712`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- The first-hurdle regression of touchdown time on race time was recomputed from the supplied data and is significant at the stated bound. [`R-05_Iwasaki_2022_Hurdles-T014-46265d4712`]
- The paper states that a significant regression was obtained at each touchdown time. [`05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
  > "As shown in Fig 1, a significant regression equation was obtained at each touchdown time against the resultant race time (p < 0.05)."
- Tests: T014

### Claim 5: Cannot be assessed (not assessable)

The claim is a monotonic trend across ten leave-one-out cross-validated R2 values. No supplied operator reproduces LOOCV-derived R2 or tests monotonicity of a printed series, and the notebook that would produce those values could not be executed, so the pattern could not be tested from the supplied evidence.

- The claim concerns a trend in the adjusted coefficient of determination across the ten hurdles, as described in the results. [`05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
  > "In both models, the adjusted coefficient of determination (R2 ) was relatively lower in the initial phase of the race (from the start to the second touchdown time) and then consistently increased up to the last touchdown time (Table 1)."
- The supplied notebook could not be executed in this review, so the leave-one-out pipeline that generates the per-hurdle R2 values was not run. [`R-05_Iwasaki_2022_Hurdles-CODE001`]

### Claim 6: Verified (summary-level arithmetic)

The summary statistics of the z-score-scaled MSE series in Table 3 were recomputed from the ten printed values: the standard deviation matches the printed 0.1415, and the mean (0.1547) is close to but does not round exactly to the printed 0.1546. The trend statements themselves (a maximum at TD6 before scaling, a linear decrease from TD1 to TD10 after scaling) were not tested by a monotonicity operator; the checks cover the summary statistics of the scaled series, not the shape of either profile.

- T015 (Arithmetic mean of the ten printed z-score-scaled MSE values in Table 3.) recomputed 0.1547, which is close to, but does not round exactly to, the printed '0.1546'. [`R-05_Iwasaki_2022_Hurdles-T015-bb02dd7572`, `05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
- T116 (Population standard deviation (np.std, ddof=0) of the ten printed z-score-scaled MSE values in Table 3.) recomputed 0.1415, which matches the printed '0.1415'. [`R-05_Iwasaki_2022_Hurdles-T116-d294e6b9d1`, `05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
- The standard deviation of the ten printed z-score-scaled MSE values reproduces the printed value, while the recomputed mean is close to but does not round to the printed mean. [`R-05_Iwasaki_2022_Hurdles-T116-d294e6b9d1`, `R-05_Iwasaki_2022_Hurdles-T015-bb02dd7572`]
- The paper describes the unscaled MSE profile as rising to TD6 and then falling towards TD10. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
  > "However, the MSEs of both models followed a similar but unique trend, in which MSEs increased up to TD6 and then consistently decreased towards TD10."
- The paper describes the scaled MSE profile as decreasing linearly from TD1 to TD10. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
  > "The MSEs were found to decrease linearly from TD1 to TD10 while the unique trend seen before unifying the scale was no longer observed."
- Tests: T015, T116

### Claim 7: Cannot be assessed (static inspection only)

The with/without reaction-time comparison in Table 2 cannot be recomputed: the supplied observations file has no reaction-time column, so the net touchdown times and the associated fit statistics have no supporting data. The claim could only be inspected against the printed text, not tested.

- The reaction-time analysis is described as using a subsample of touchdown-time records that reported reaction times. [`05_Iwasaki_2022_Hurdles:paper.pdf:p3`]
  > "The net touchdown times with reported reaction times were extracted from the data of touchdown times (N = 81)."
- The paper states that removing reaction time improved the fit only at the first hurdle. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
  > "The regression equation yielded from the net touchdown times (i.e., without reaction time) improved the goodness of fit only at the first hurdle (TD1 in Table 2)."
- Tests: T016, T017

## Data and code check

### Verified

- T101 (Smallest of the ten printed present-study adjusted R2 values in Table 1, i.e. the lower end of the stated R2 range.) recomputed 0.527, which matches the printed '0.527'. [`R-05_Iwasaki_2022_Hurdles-T101-30e21a62dd`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T102 (Largest of the ten printed present-study adjusted R2 values in Table 1, i.e. the upper end of the stated R2 range.) recomputed 0.981, which matches the printed '0.981'. [`R-05_Iwasaki_2022_Hurdles-T102-e1160e752e`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T103 (Smallest of the ten printed present-study MSE values in Table 1, i.e. the lower end of the stated MSE range.) recomputed 0.0015, which matches the printed '0.0015'. [`R-05_Iwasaki_2022_Hurdles-T103-844454c59d`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T104 (Largest of the ten printed present-study MSE values in Table 1, i.e. the upper end of the stated MSE range.) recomputed 0.0028, which matches the printed '0.0028'. [`R-05_Iwasaki_2022_Hurdles-T104-d14ca71343`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T105 (Smallest of the ten printed present-study MAE values in Table 1, i.e. the lower end of the stated MAE range.) recomputed 0.019, which matches the printed '0.019'. [`R-05_Iwasaki_2022_Hurdles-T105-13036e87ec`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T106 (Largest of the ten printed present-study MAE values in Table 1, i.e. the upper end of the stated MAE range.) recomputed 0.033, which matches the printed '0.033'. [`R-05_Iwasaki_2022_Hurdles-T106-703a15f503`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T107 (Smallest of the ten printed Miyashiro-model adjusted R2 values in Table 1, i.e. the lower end of the stated R2 range.) recomputed 0.481, which matches the printed '0.481'. [`R-05_Iwasaki_2022_Hurdles-T107-b20e2f83e4`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T108 (Largest of the ten printed Miyashiro-model adjusted R2 values in Table 1, i.e. the upper end of the stated R2 range.) recomputed 0.979, which matches the printed '0.979'. [`R-05_Iwasaki_2022_Hurdles-T108-b1b6b1181c`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T109 (Smallest of the ten printed Miyashiro-model MSE values in Table 1, i.e. the lower end of the stated MSE range.) recomputed 0.0017, which matches the printed '0.0017'. [`R-05_Iwasaki_2022_Hurdles-T109-48d6d37264`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T110 (Largest of the ten printed Miyashiro-model MSE values in Table 1, i.e. the upper end of the stated MSE range.) recomputed 0.0039, which matches the printed '0.0039'. [`R-05_Iwasaki_2022_Hurdles-T110-380c452f21`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T112 (Largest of the ten printed Miyashiro-model MAE values in Table 1, i.e. the upper end of the stated MAE range.) recomputed 0.063, which matches the printed '0.063'. [`R-05_Iwasaki_2022_Hurdles-T112-297bc68efb`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- T006 (Arithmetic mean of the ten printed present-study R2 values in Table 1.) recomputed 0.8461, which matches the printed '0.846'. [`R-05_Iwasaki_2022_Hurdles-T006-c60d908f8f`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T012 (Population standard deviation of the ten printed present-study R2 values about their printed mean.) recomputed 0.1406, which matches the printed '0.141'. [`R-05_Iwasaki_2022_Hurdles-T012-3b694640c1`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T009 (Arithmetic mean of the ten printed Miyashiro R2 values in Table 1.) recomputed 0.8099, which matches the printed '0.810'. [`R-05_Iwasaki_2022_Hurdles-T009-43d09f9ad0`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T007 (Arithmetic mean of the ten printed present-study MSE values in Table 1.) recomputed 0.00223, which matches the printed '0.0022'. [`R-05_Iwasaki_2022_Hurdles-T007-078a12ac2f`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T113 (Population standard deviation (np.std, ddof=0) of the ten printed present-study MSE values in Table 1.) recomputed 0.000431, which matches the printed '0.0004'. [`R-05_Iwasaki_2022_Hurdles-T113-2c97a044e4`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T010 (Arithmetic mean of the ten printed Miyashiro MSE values in Table 1.) recomputed 0.00287, which matches the printed '0.0029'. [`R-05_Iwasaki_2022_Hurdles-T010-60e74e5b7a`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T114 (Population standard deviation (np.std, ddof=0) of the ten printed Miyashiro-model MSE values in Table 1.) recomputed 0.000724, which matches the printed '0.0007'. [`R-05_Iwasaki_2022_Hurdles-T114-6f81679e53`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T008 (Arithmetic mean of the ten printed present-study MAE values in Table 1.) recomputed 0.0283, which matches the printed '0.028'. [`R-05_Iwasaki_2022_Hurdles-T008-434b3375e7`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T115 (Population standard deviation (np.std, ddof=0) of the ten printed present-study MAE values in Table 1.) recomputed 0.003689, which matches the printed '0.004'. [`R-05_Iwasaki_2022_Hurdles-T115-b6bfe8b58e`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T011 (Arithmetic mean of the ten printed Miyashiro MAE values in Table 1.) recomputed 0.0478, which matches the printed '0.048'. [`R-05_Iwasaki_2022_Hurdles-T011-74d64d013d`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T013 (Population standard deviation of the ten printed Miyashiro MAE values about their printed mean.) recomputed 0.0108, which matches the printed '0.011'. [`R-05_Iwasaki_2022_Hurdles-T013-65eb7cc525`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T001 (Counts the analysed race rows present in the supplied observations table.) recomputed 151, which matches the printed '151'. [`R-05_Iwasaki_2022_Hurdles-T001-e09be664a9`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T002 (Mean race time over all rows of the supplied data.) recomputed 13.65, which matches the printed '13.65'. [`R-05_Iwasaki_2022_Hurdles-T002-1eb3ca40dc`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T003 (Standard deviation of race time over all rows of the supplied data.) recomputed 0.3305, which matches the printed '0.33'. [`R-05_Iwasaki_2022_Hurdles-T003-fc3654f299`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T004 (Minimum race time in the supplied data.) recomputed 12.91, which matches the printed '12.91'. [`R-05_Iwasaki_2022_Hurdles-T004-badecaa800`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T005 (Maximum race time in the supplied data.) recomputed 14.47, which matches the printed '14.47'. [`R-05_Iwasaki_2022_Hurdles-T005-47c3d9aee0`, `05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
- T014 (OLS slope p-value for the first touchdown time regressed on race time over all supplied rows.) recomputed 1.33e-38, which is within the printed bound '0.05'. [`R-05_Iwasaki_2022_Hurdles-T014-46265d4712`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- T015 (Arithmetic mean of the ten printed z-score-scaled MSE values in Table 3.) recomputed 0.1547, which is close to, but does not round exactly to, the printed '0.1546'. [`R-05_Iwasaki_2022_Hurdles-T015-bb02dd7572`, `05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
- T116 (Population standard deviation (np.std, ddof=0) of the ten printed z-score-scaled MSE values in Table 3.) recomputed 0.1415, which matches the printed '0.1415'. [`R-05_Iwasaki_2022_Hurdles-T116-d294e6b9d1`, `05_Iwasaki_2022_Hurdles:paper.pdf:p6`]

### Failed

- T018 (Population standard deviation of the ten printed Miyashiro R2 values about their printed mean.) recomputed 0.1583, which does not match the printed '0.160'. A blind re-check, made without the printed value, found that the test follows the paper's described method. [`R-05_Iwasaki_2022_Hurdles-T018-90bb43ad95`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]

### Could not be run

- T111 (Smallest of the ten printed Miyashiro-model MAE values in Table 1, i.e. the lower end of the stated MAE range.) ran, but its result could not be compared with the printed '0.034': not comparable: the test takes the printed '0.034' as its input 'a' and computes another quantity from it (0.031) [`R-05_Iwasaki_2022_Hurdles-T111-779edec094`, `05_Iwasaki_2022_Hurdles:paper.pdf:p1`]
- Supplied code code/analysis.ipynb was not executed because Docker isolation is unavailable; it was indexed for line-level citation only. [`R-05_Iwasaki_2022_Hurdles-CODE001`, `05_Iwasaki_2022_Hurdles:code/analysis.ipynb`]

## Reporting gaps

### Documented problems

- The sentence about better generalization cites Table 2, but Table 2 is the with/without reaction-time comparison; the model comparison is in Table 1. [`05_Iwasaki_2022_Hurdles:paper.pdf:p7`]
  > "Consequently, the model of the present study showed a better generalization than the model of Miyashiro et al. [15] (Table 2)."
- The text says data came from seven previous studies but lists only five reference numbers. [`05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
  > "We obtained 154 data samples from seven previous studies [5, 13, 14, 19, 20]."
- Unconfirmed discrepancy, claim 1 (this value is printed beside the claim, not in its statement): T018 (Population standard deviation of the ten printed Miyashiro R2 values about their printed mean.) recomputed 0.1583, which does not match the printed '0.160'. A blind re-check, made without the printed value, found that the test follows the paper's described method. [`R-05_Iwasaki_2022_Hurdles-T018-90bb43ad95`, `05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
- The mean of the ten printed z-score-scaled MSE values in Table 3 recomputes to 0.1547, which is close to but does not round to the printed 0.1546, a small reporting discrepancy in that table. [`R-05_Iwasaki_2022_Hurdles-T015-bb02dd7572`, `05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
  > "Mean (SD) 0.846 (0.141) 0.849 (0.138) 0.0022 (0.0004) 0.1546 (0.1415)"
- The notebook indexes the touchdown columns as everything after the race-time column (`dataset[:, 1:]`). [`05_Iwasaki_2022_Hurdles:code/analysis.ipynb:cell5`]
  > "race_times = dataset[:, 0]
touchdown_lists = dataset[:, 1:]"

### Missing information

- Claim 1 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`05_Iwasaki_2022_Hurdles:paper.pdf:p1`, `R-05_Iwasaki_2022_Hurdles-T101-30e21a62dd`, `R-05_Iwasaki_2022_Hurdles-T102-e1160e752e`]
- Claim 2 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`, `R-05_Iwasaki_2022_Hurdles-T007-078a12ac2f`, `R-05_Iwasaki_2022_Hurdles-T113-2c97a044e4`]
- Claim 5 cannot be tested with the supplied files: The claim is a monotonic trend across ten LOOCV-derived R2 values; no supplied operator reproduces leave-one-out cross-validated R2 or tests monotonicity of a printed series. [`05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
- Claim 6 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`, `R-05_Iwasaki_2022_Hurdles-T015-bb02dd7572`, `R-05_Iwasaki_2022_Hurdles-T116-d294e6b9d1`]
- Claim 7 could only be inspected, not recomputed from the supplied files. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
- Per-race leave-one-out prediction errors are not supplied, so the significance tests behind the reported MSE and MAE p-values cannot be rebuilt from the files. [`05_Iwasaki_2022_Hurdles:paper.pdf:p5`]
  > "Of these variables, the mean values of MSE (p = 0.035) and MAE (p < 0.001) were significantly lower in the model of the present study than those in the model of Miyashiro et al. [15]."
- The races excluded between the initially obtained samples and the analysed set are not identified in the supplied table, so the exclusion rule cannot be reproduced. [`05_Iwasaki_2022_Hurdles:paper.pdf:p2`]
  > "We obtained 154 data samples from seven previous studies [5, 13, 14, 19, 20]."
- The per-hurdle pairwise comparison of the two models across all ten hurdles was not recomputed; only the range endpoints of the printed values were checked, and the lower end of the Miyashiro MAE range remains unchecked. [`R-05_Iwasaki_2022_Hurdles-T111-779edec094`]
- The regression significance at hurdles beyond the first was not recomputed, so the 'at each touchdown time' part of that result rests on the printed statement alone. [`05_Iwasaki_2022_Hurdles:paper.pdf:p4`]
  > "As shown in Fig 1, a significant regression equation was obtained at each touchdown time against the resultant race time (p < 0.05)."
- No supplied operator reproduces leave-one-out cross-validated R2 or tests the monotonicity of the per-hurdle R2 and MSE series, so the trend claims could not be tested. [`05_Iwasaki_2022_Hurdles:paper.pdf:p6`]
  > "In both models, the adjusted coefficient of determination (R2 ) was relatively lower in the initial phase of the race (from the start to the second touchdown time) and then consistently increased up to the last touchdown time (Table 1)."

## Questions for the authors

1. How is the tenth touchdown time defined in the analysis? The notebook takes every column after race time as a touchdown column, but the supplied observations table has eleven numeric columns after Time (App, TD1-TD9, Run-in), so TD10 would have to be derived.
2. Is the reported R2 an adjusted coefficient of determination as labelled, or the squared correlation between observed and leave-one-out predicted values as computed in the supplied code? Please state the estimator explicitly.
3. Please provide the reaction times for the subsample used in the with/without reaction-time comparison, or the per-race net touchdown times, so that Table 2 can be reproduced.
4. Please supply the per-race leave-one-out prediction errors, or the test statistics, behind the reported p-values for the mean MSE and MAE differences.
5. Which races were excluded between the initially obtained samples and the analysed set, and by what operational rule was an abrupt touchdown-time change identified?
6. Please reconcile the standard deviation printed for the Miyashiro R2 values (0.160) with the value obtained from the ten printed per-hurdle values (0.1583).

## Recommendation

**Major revision** (confidence: High)

The headline comparison, the sample description and the first-hurdle regression reproduce from the printed tables and the supplied data, but the goodness-of-fit metric is mislabelled relative to the supplied code, the code cannot be run on the supplied table as written, the reaction-time analysis has no supporting data, and the trend claims and the significance tests are not reproducible from the files. These are substantive reporting and reproducibility issues rather than fatal errors.

## Sources

Where each id cited above points (receipts are the recorded runs of the tests).

| Id | Where | What it shows |
|---|---|---|
| `05_Iwasaki_2022_Hurdles:paper.pdf:p1` | paper.pdf, page 1 |  |
| `05_Iwasaki_2022_Hurdles:paper.pdf:p5` | paper.pdf, page 5 | "Of these variables, the mean values of MSE (p = 0.035) and MAE (p < 0.001) were significantly lower in the model of the present study than those in the model of Miyashiro et al...." |
| `05_Iwasaki_2022_Hurdles:paper.pdf:p2` | paper.pdf, page 2 | "We obtained 154 data samples from seven previous studies [5, 13, 14, 19, 20]." |
| `05_Iwasaki_2022_Hurdles:paper.pdf:p4` | paper.pdf, page 4 | "Mean (SD) 0.846 (0.141) 0.810 (0.160)" |
| `05_Iwasaki_2022_Hurdles:paper.pdf:p6` | paper.pdf, page 6 | "In both models, the adjusted coefficient of determination (R2 ) was relatively lower in the initial phase of the race (from the start to the second touchdown time) and then cons..." |
| `R-05_Iwasaki_2022_Hurdles-T101-30e21a62dd` | test T101 (formula) on paper.pdf, page 4 | computed 0.527; matches the printed 0.527 |
| `R-05_Iwasaki_2022_Hurdles-T102-e1160e752e` | test T102 (formula) on paper.pdf, page 4 | computed 0.981; matches the printed 0.981 |
| `R-05_Iwasaki_2022_Hurdles-T103-844454c59d` | test T103 (formula) on paper.pdf, page 4 | computed 0.0015; matches the printed 0.0015 |
| `R-05_Iwasaki_2022_Hurdles-T104-d14ca71343` | test T104 (formula) on paper.pdf, page 4 | computed 0.0028; matches the printed 0.0028 |
| `R-05_Iwasaki_2022_Hurdles-T105-13036e87ec` | test T105 (formula) on paper.pdf, page 4 | computed 0.019; matches the printed 0.019 |
| `R-05_Iwasaki_2022_Hurdles-T106-703a15f503` | test T106 (formula) on paper.pdf, page 4 | computed 0.033; matches the printed 0.033 |
| `R-05_Iwasaki_2022_Hurdles-T107-b20e2f83e4` | test T107 (formula) on paper.pdf, page 4 | computed 0.481; matches the printed 0.481 |
| `R-05_Iwasaki_2022_Hurdles-T108-b1b6b1181c` | test T108 (formula) on paper.pdf, page 4 | computed 0.979; matches the printed 0.979 |
| `R-05_Iwasaki_2022_Hurdles-T109-48d6d37264` | test T109 (formula) on paper.pdf, page 4 | computed 0.0017; matches the printed 0.0017 |
| `R-05_Iwasaki_2022_Hurdles-T110-380c452f21` | test T110 (formula) on paper.pdf, page 4 | computed 0.0039; matches the printed 0.0039 |
| `R-05_Iwasaki_2022_Hurdles-T112-297bc68efb` | test T112 (formula) on paper.pdf, page 4 | computed 0.063; matches the printed 0.063 |
| `R-05_Iwasaki_2022_Hurdles-T006-c60d908f8f` | test T006 (formula) on paper.pdf, page 4 | computed 0.8461; matches the printed 0.846 |
| `R-05_Iwasaki_2022_Hurdles-T012-3b694640c1` | test T012 (formula) on paper.pdf, page 4 | computed 0.1406; matches the printed 0.141 |
| `R-05_Iwasaki_2022_Hurdles-T009-43d09f9ad0` | test T009 (formula) on paper.pdf, page 4 | computed 0.8099; matches the printed 0.81 |
| `R-05_Iwasaki_2022_Hurdles-T018-90bb43ad95` | test T018 (formula) on paper.pdf, page 4 | computed 0.1583; does not match the printed 0.16 |
| `R-05_Iwasaki_2022_Hurdles-T111-779edec094` | test T111 (formula) on paper.pdf, page 4 | computed 0.031; was not compared with the printed 0.034 |
| `R-05_Iwasaki_2022_Hurdles-T007-078a12ac2f` | test T007 (formula) on paper.pdf, page 4 | computed 0.00223; matches the printed 0.0022 |
| `R-05_Iwasaki_2022_Hurdles-T113-2c97a044e4` | test T113 (formula) on paper.pdf, page 4 | computed 0.000431; matches the printed 0.0004 |
| `R-05_Iwasaki_2022_Hurdles-T010-60e74e5b7a` | test T010 (formula) on paper.pdf, page 4 | computed 0.00287; matches the printed 0.0029 |
| `R-05_Iwasaki_2022_Hurdles-T114-6f81679e53` | test T114 (formula) on paper.pdf, page 4 | computed 0.000724; matches the printed 0.0007 |
| `R-05_Iwasaki_2022_Hurdles-T008-434b3375e7` | test T008 (formula) on paper.pdf, page 4 | computed 0.0283; matches the printed 0.028 |
| `R-05_Iwasaki_2022_Hurdles-T115-b6bfe8b58e` | test T115 (formula) on paper.pdf, page 4 | computed 0.003689; matches the printed 0.004 |
| `R-05_Iwasaki_2022_Hurdles-T011-74d64d013d` | test T011 (formula) on paper.pdf, page 4 | computed 0.0478; matches the printed 0.048 |
| `R-05_Iwasaki_2022_Hurdles-T013-65eb7cc525` | test T013 (formula) on paper.pdf, page 4 | computed 0.0108; matches the printed 0.011 |
| `R-05_Iwasaki_2022_Hurdles-T001-e09be664a9` | test T001 (cohort_count) on data/observations.csv | computed 151; matches the printed 151 |
| `R-05_Iwasaki_2022_Hurdles-T002-1eb3ca40dc` | test T002 (grouped_aggregate) on data/observations.csv | computed 13.65; matches the printed 13.65 |
| `R-05_Iwasaki_2022_Hurdles-T003-fc3654f299` | test T003 (grouped_aggregate) on data/observations.csv | computed 0.3305; matches the printed 0.33 |
| `R-05_Iwasaki_2022_Hurdles-T004-badecaa800` | test T004 (grouped_aggregate) on data/observations.csv | computed 12.91; matches the printed 12.91 |
| `R-05_Iwasaki_2022_Hurdles-T005-47c3d9aee0` | test T005 (grouped_aggregate) on data/observations.csv | computed 14.47; matches the printed 14.47 |
| `R-05_Iwasaki_2022_Hurdles-T014-46265d4712` | test T014 (linear_regression) on data/observations.csv | computed 1.33e-38; matches the printed 0.05 |
| `R-05_Iwasaki_2022_Hurdles-CODE001` | test CODE001 (supplied code) on code/analysis.ipynb | did not run: isolation_unavailable |
| `R-05_Iwasaki_2022_Hurdles-T015-bb02dd7572` | test T015 (formula) on paper.pdf, page 6 | computed 0.1547; matches the printed 0.1546 |
| `R-05_Iwasaki_2022_Hurdles-T116-d294e6b9d1` | test T116 (formula) on paper.pdf, page 6 | computed 0.1415; matches the printed 0.1415 |
| `05_Iwasaki_2022_Hurdles:paper.pdf:p3` | paper.pdf, page 3 | "The net touchdown times with reported reaction times were extracted from the data of touchdown times (N = 81)." |
| `05_Iwasaki_2022_Hurdles:code/analysis.ipynb` | code/analysis.ipynb | import matplotlib.pyplot as plt import numpy as np import pandas as pd from sklearn.linear_model import LinearRegression from sklearn.metrics import mean_absolute_error from skl... |
| `05_Iwasaki_2022_Hurdles:paper.pdf:p7` | paper.pdf, page 7 | "Consequently, the model of the present study showed a better generalization than the model of Miyashiro et al. [15] (Table 2)." |
| `05_Iwasaki_2022_Hurdles:code/analysis.ipynb:cell5` | code/analysis.ipynb, notebook cell 5 | race_times = dataset[:, 0] touchdown_lists = dataset[:, 1:] print( "the number of races: {}, the number of touchdowns: {}".format( *touchdown_lists.shape )) |
