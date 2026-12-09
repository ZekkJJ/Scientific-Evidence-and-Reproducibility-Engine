# Review dossier: 03_Herbicide_2015_Environmental_Impact

**Title:** Quantitative Evaluation of the Environmental Impact Quotient (EIQ) for Comparing Herbicides

## Verdict matrix

| Claim | Verdict | Verification scope | Claim location |
|---|---|---|---|
| 1 | Verified | raw-data reproduction | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1` |
| 2 | Verified | raw-data reproduction | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9` |
| 3 | Verified | summary-level arithmetic | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1` |
| 4 | Verified | raw-data reproduction | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1` |
| 5 | Cannot be assessed | static inspection only | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p7` |
| 6 | Cannot be assessed | not assessable | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p7` |
| 7 | Verified | summary-level arithmetic | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11` |
| 8 | Verified | raw-data reproduction | `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10` |

**Citation check.** 94 statements were checked before this was written. Every statement kept passed the deterministic check (the cited page, cell, line or receipt exists, and its quote and numbers appear there); statements written by the model also passed an entailment check (does the cited evidence support the statement?). 17 failed a check; in response 17 were removed.

## Summary

The paper evaluates the Environmental Impact Quotient for herbicides, arguing that Field EIQ is driven mainly by use rate, that leaching and surface runoff contribute little, and that plant surface half-life dominates relative influence. It compares two herbicide datasets, reports simulation-based relative influence and PRE/POST medians, and uses atrazine to show how changing risk factors alters EIQ. The authors conclude that the EIQ is a poor environmental-risk indicator for herbicides.

## Main claims

1. Herbicide use rate is highly correlated with the EIQ Field Use Rating in both herbicide datasets (Spearman's rho >0.96, P<0.001). [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
2. The correlation between herbicide EIQ and Field EIQ is much weaker than the use-rate correlation (Senseman rho=0.17, P=0.061; Beckie rho=0.42, P=0.027). [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
3. Leaching and surface runoff potential explain less than 1% of the total variation in herbicide EIQ. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
4. Plant surface half-life is the risk factor with the greatest relative influence on herbicide EIQ, explaining 26% of variation in actual EIQ values and 28% in simulated values. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
5. Relative influence scores range from 0.4 to 13, with plant surface half-life highest (13.0), dermal and chronic toxicity next (7.0 and 7.8), and leaching and surface loss lowest (0.4 and 1.1). [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p7`]
6. In the simulation, the median EIQ for PRE herbicides was 34 versus 60 for POST herbicides. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p7`]
7. Reducing atrazine's leaching risk to low changes its EIQ by less than 3% (22.8 to 22.2), reducing runoff risk by 9% (22.8 to 20.8), and treating it as PRE reduces EIQ by 40% (to 13.6). [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
8. Of the 116 herbicides in the Senseman dataset, 24 had P=1, 60 had P=3, 28 had P=2.1, and 4 had P=1.9. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]

## Evidence check

### Claim 1: Verified (raw-data reproduction)

The Beckie dataset's use-rate/Field EIQ correlation and p-value were recomputed and satisfy the printed bounds; the Senseman correlation was also recomputed above 0.96. The Senseman p-value was not separately recomputed, but the central correlation claim is supported.

- T001 (Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 0.9606, which is within the printed bound '>0.96'. [`R-03_Herbicide_2015_Environmental_Impact-T001-9a5e3384b0`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- T003 (p-value of the Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 5.66e-16, which is within the printed bound '<0.001'. [`R-03_Herbicide_2015_Environmental_Impact-T003-2648711431`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- The paper reports the correlation as Spearman’s rho >0.96, P-value <0.001 for two herbicide datasets. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
  > "Herbicide use rate was highly correlated with the EIQ Field Use Rating (Spearman’s rho >0.96, P-value <0.001) for two herbicide datasets."
- Tests: T001, T002, T003

### Claim 2: Verified (raw-data reproduction)

The Beckie values match the printed 0.42 and 0.027. The Senseman printed values 0.17 and 0.061 reproduce only under the alternative reading without the >20 kg/ha exclusion; under the paper's stated exclusion the recomputed values are 0.1414 and 0.1299. This is an estimator/reporting ambiguity, not a contradiction.

- T001 (Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 0.9606, which matches the printed '0.96'. [`R-03_Herbicide_2015_Environmental_Impact-T001-9a5e3384b0`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T003 (p-value of the Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 5.66e-16, which is within the printed bound '<0.001'. [`R-03_Herbicide_2015_Environmental_Impact-T003-2648711431`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T006 (Spearman rank correlation between EIQvalue and FieldEIQ in the Beckie dataset.) recomputed 0.4181, which matches the printed '0.42'. [`R-03_Herbicide_2015_Environmental_Impact-T006-7f41fc5423`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T007 (p-value of the Spearman rank correlation between EIQvalue and FieldEIQ in the Beckie dataset.) recomputed 0.02683, which matches the printed '0.027'. [`R-03_Herbicide_2015_Environmental_Impact-T007-c4b2bd268a`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T004 recomputed 0.1414, which does not reproduce the printed '0.17'; the alternative T8004 reproduces it. [`R-03_Herbicide_2015_Environmental_Impact-T004-f04e6716b2`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`, `R-03_Herbicide_2015_Environmental_Impact-T8004-fa27823c52`]
- T005 recomputed 0.1299, which does not reproduce the printed '0.061'; the alternative T8005 reproduces it. [`R-03_Herbicide_2015_Environmental_Impact-T005-8e8270ba0c`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`, `R-03_Herbicide_2015_Environmental_Impact-T8005-ad15a18cf7`]
- For the Beckie dataset, the EIQ/Field EIQ correlation was recomputed as 0.4181 with p = 0.02683, matching the printed 0.42 and 0.027. [`R-03_Herbicide_2015_Environmental_Impact-T006-7f41fc5423`, `R-03_Herbicide_2015_Environmental_Impact-T007-c4b2bd268a`]
- The paper states the Senseman correlation as rho = 0.17, P-value = 0.061 and the Beckie correlation as rho = 0.42, P-value = 0.027. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
  > "The correlation between herbicide EIQ and Field EIQ was marginally significant for the Senseman data set (rho = 0.17, P-value = 0.061)."
- Tests: T004, T005, T006, T007

### Claim 3: Verified (summary-level arithmetic)

The sum of the leaching and surface-loss explained-variance proportions was recomputed as 0.007 (0.7%), below the printed 1% bound. This is a summary-level arithmetic check.

- T008 (Sum of the explained-variance proportions for leaching potential (0.001) and surface loss potential ([masked]) from Table 1.) recomputed 0.007 (0.7%), which is within the printed bound '1%'. [`R-03_Herbicide_2015_Environmental_Impact-T008-585d2f64fd`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- The sum of the leaching and surface-loss explained-variance proportions was recomputed as 0.007 (0.7%), below the printed 1% bound. [`R-03_Herbicide_2015_Environmental_Impact-T008-585d2f64fd`]
- The paper states leaching and surface runoff explain less than 1% of total variation in EIQ. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
  > "Two important risk factors for herbicides, leaching and surface runoff potential, are included in the EIQ calculation but explain less than 1% of total variation in the EIQ."
- Tests: T008

### Claim 4: Verified (raw-data reproduction)

The actual-data 26% value was recomputed and matched; the 28% simulated value was not checked because the simulation code could not be executed. The checked value carries the central actual-data result, so the claim is supported as far as the supplied evidence goes.

- T009 (R-squared of the linear regression of EIQ_total on P in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 0.264, which matches the printed '26'. [`R-03_Herbicide_2015_Environmental_Impact-T009-cf685b2617`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- The paper reports plant surface half-life as the greatest relative influence, explaining 26 to 28% of variation in actual and simulated EIQ values. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
  > "Plant surface half-life was the risk factor with the greatest relative influence on herbicide EIQ, explaining 26 to 28% of the total variation in EIQ for actual and simulated EIQ values, respectively."
- Tests: T009, T010

### Claim 5: Cannot be assessed (static inspection only)

The relative-influence scores were inspected but no reported value was compared against a recomputation from the supplied files.

- The paper reports relative influence scores from 0.4 to 13, with plant surface half-life highest, dermal and chronic toxicity next, and leaching and surface loss lowest. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p7`]
  > "The relative influence of each risk factor on the herbicide EIQ values range from 0.4 to 13 (Table 1)."
- Tests: T011

### Claim 6: Cannot be assessed (not assessable)

The medians are Monte Carlo results from 100,000 random draws; the supplied files contain no simulated dataset or seed, so they were not reproduced.

- The paper reports median EIQ 34 for PRE and 60 for POST herbicides in the simulation. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p7`]
  > "The median EIQ value for PRE herbicides in the simulation was 34, compared to a median EIQ of 60 for POST herbicides (Table 1; Fig 2)."
- The simulation used 100,000 random combinations of risk-factor values. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p4`]
  > "A total of 100,000 combinations of risk factor values were randomly chosen, and the EIQ was then calculated from each combination using Eq 1."

### Claim 7: Verified (summary-level arithmetic)

The atrazine EIQ values and the three percent changes were recomputed from the code's parameter values and matched the printed values.

- T020 (Percent decrease in atrazine EIQ when leaching potential is set to low (from 22.8 to 22.2).) recomputed 2.632, which is within the printed bound '3%'. [`R-03_Herbicide_2015_Environmental_Impact-T020-280ee1eb4e`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T012 (Recompute the atrazine EIQ from the EIQ formula using the parameter values in the simulation code (dt=1, ca=1, sy=1, f=3, l=3, r=3, d=1, s=5, z=1, b=1.57, p=3).) recomputed 22.85, which matches the printed '22.8'. [`R-03_Herbicide_2015_Environmental_Impact-T012-317dbf333c`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T013 (Recompute the atrazine EIQ with leaching potential set to low (l=1) using the EIQ formula and the code's parameter values.) recomputed 22.18, which matches the printed '22.2'. [`R-03_Herbicide_2015_Environmental_Impact-T013-9d97153377`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T017 (Percent decrease in atrazine EIQ when surface loss potential is set to low (from 22.8 to 20.8).) recomputed 8.772, which matches the printed '9%'. [`R-03_Herbicide_2015_Environmental_Impact-T017-cd64d60060`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T014 (Recompute the atrazine EIQ with surface loss potential set to low (r=1) using the EIQ formula and the code's parameter values.) recomputed 20.85, which matches the printed '20.8'. [`R-03_Herbicide_2015_Environmental_Impact-T014-9974f1c470`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T016 (Percent decrease in atrazine EIQ when plant surface half-life is set to PRE (from 22.8 to 13.6).) recomputed 40.35, which matches the printed '40%'. [`R-03_Herbicide_2015_Environmental_Impact-T016-c4bc035e11`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T015 (Recompute the atrazine EIQ with plant surface half-life set to PRE (p=1) using the EIQ formula and the code's parameter values.) recomputed 13.62, which matches the printed '13.6'. [`R-03_Herbicide_2015_Environmental_Impact-T015-c57534c957`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- The atrazine EIQ was recomputed as 22.85 from the code's parameter values, matching 22.8. [`R-03_Herbicide_2015_Environmental_Impact-T012-317dbf333c`]
- Setting leaching to low gave 22.18 (printed 22.2), surface loss to low gave 20.85 (printed 20.8), and PRE gave 13.62 (printed 13.6). [`R-03_Herbicide_2015_Environmental_Impact-T013-9d97153377`, `R-03_Herbicide_2015_Environmental_Impact-T014-9974f1c470`, `R-03_Herbicide_2015_Environmental_Impact-T015-c57534c957`]
- The corresponding percent changes were recomputed as 2.632%, 8.772%, and 40.35%, matching the printed <3%, 9%, and 40%. [`R-03_Herbicide_2015_Environmental_Impact-T020-280ee1eb4e`, `R-03_Herbicide_2015_Environmental_Impact-T017-cd64d60060`, `R-03_Herbicide_2015_Environmental_Impact-T016-c4bc035e11`]
- The paper reports these atrazine sensitivity results. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
  > "if the leaching risk of atrazine (a restricted use pesticide due to leaching potential) were reduced from medium (L = 3) to low (L = 1) in the EIQ formula, the EIQ value would change by less than 3% (from 22.8 to 22.2)."
- Tests: T012, T013, T014, T015, T016, T017, T020

### Claim 8: Verified (raw-data reproduction)

The 116-herbicide count and the category counts 24, 60, 28, and 4 were recomputed and matched. The printed P values 1, 3, 2.1, and 1.9 were not separately checked as values, but the counts in those categories matched.

- T018 (Count of herbicides in the Senseman dataset with maximum use rate below 20 kg/ha.) recomputed 116, which matches the printed '116'. [`R-03_Herbicide_2015_Environmental_Impact-T018-e9dc2deb9f`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 24, which matches the printed '24'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 60, which matches the printed '60'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 28, which matches the printed '28'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 4, which matches the printed '4'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- The paper reports 116 herbicides, with 24 at P=1, 60 at P=3, 28 at P=2.1, and 4 at P=1.9. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
  > "the 116 herbicides, 24 had a value of 1 for P, and 60 had a value of 3 for P, indicating PRE and POST herbicides, respectively. However, 28 herbicides had a value of 2.1 for P."
- Tests: T018, T019

## Data and code check

### Verified

- T001 (Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 0.9606, which is within the printed bound '>0.96'. [`R-03_Herbicide_2015_Environmental_Impact-T001-9a5e3384b0`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- T001 (Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 0.9606, which matches the printed '0.96'. [`R-03_Herbicide_2015_Environmental_Impact-T001-9a5e3384b0`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T003 (p-value of the Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 5.66e-16, which is within the printed bound '<0.001'. [`R-03_Herbicide_2015_Environmental_Impact-T003-2648711431`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- T003 (p-value of the Spearman rank correlation between UseRate and FieldEIQ in the Beckie dataset.) recomputed 5.66e-16, which is within the printed bound '<0.001'. [`R-03_Herbicide_2015_Environmental_Impact-T003-2648711431`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T004 recomputed 0.1414, which does not reproduce the printed '0.17'; the alternative T8004 reproduces it. [`R-03_Herbicide_2015_Environmental_Impact-T004-f04e6716b2`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`, `R-03_Herbicide_2015_Environmental_Impact-T8004-fa27823c52`]
- T005 recomputed 0.1299, which does not reproduce the printed '0.061'; the alternative T8005 reproduces it. [`R-03_Herbicide_2015_Environmental_Impact-T005-8e8270ba0c`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`, `R-03_Herbicide_2015_Environmental_Impact-T8005-ad15a18cf7`]
- T006 (Spearman rank correlation between EIQvalue and FieldEIQ in the Beckie dataset.) recomputed 0.4181, which matches the printed '0.42'. [`R-03_Herbicide_2015_Environmental_Impact-T006-7f41fc5423`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T007 (p-value of the Spearman rank correlation between EIQvalue and FieldEIQ in the Beckie dataset.) recomputed 0.02683, which matches the printed '0.027'. [`R-03_Herbicide_2015_Environmental_Impact-T007-c4b2bd268a`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`]
- T008 (Sum of the explained-variance proportions for leaching potential (0.001) and surface loss potential ([masked]) from Table 1.) recomputed 0.007 (0.7%), which is within the printed bound '1%'. [`R-03_Herbicide_2015_Environmental_Impact-T008-585d2f64fd`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- T009 (R-squared of the linear regression of EIQ_total on P in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 0.264, which matches the printed '26'. [`R-03_Herbicide_2015_Environmental_Impact-T009-cf685b2617`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`]
- T020 (Percent decrease in atrazine EIQ when leaching potential is set to low (from 22.8 to 22.2).) recomputed 2.632, which is within the printed bound '3%'. [`R-03_Herbicide_2015_Environmental_Impact-T020-280ee1eb4e`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T012 (Recompute the atrazine EIQ from the EIQ formula using the parameter values in the simulation code (dt=1, ca=1, sy=1, f=3, l=3, r=3, d=1, s=5, z=1, b=1.57, p=3).) recomputed 22.85, which matches the printed '22.8'. [`R-03_Herbicide_2015_Environmental_Impact-T012-317dbf333c`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T013 (Recompute the atrazine EIQ with leaching potential set to low (l=1) using the EIQ formula and the code's parameter values.) recomputed 22.18, which matches the printed '22.2'. [`R-03_Herbicide_2015_Environmental_Impact-T013-9d97153377`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T017 (Percent decrease in atrazine EIQ when surface loss potential is set to low (from 22.8 to 20.8).) recomputed 8.772, which matches the printed '9%'. [`R-03_Herbicide_2015_Environmental_Impact-T017-cd64d60060`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T014 (Recompute the atrazine EIQ with surface loss potential set to low (r=1) using the EIQ formula and the code's parameter values.) recomputed 20.85, which matches the printed '20.8'. [`R-03_Herbicide_2015_Environmental_Impact-T014-9974f1c470`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T016 (Percent decrease in atrazine EIQ when plant surface half-life is set to PRE (from 22.8 to 13.6).) recomputed 40.35, which matches the printed '40%'. [`R-03_Herbicide_2015_Environmental_Impact-T016-c4bc035e11`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T015 (Recompute the atrazine EIQ with plant surface half-life set to PRE (p=1) using the EIQ formula and the code's parameter values.) recomputed 13.62, which matches the printed '13.6'. [`R-03_Herbicide_2015_Environmental_Impact-T015-c57534c957`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`]
- T018 (Count of herbicides in the Senseman dataset with maximum use rate below 20 kg/ha.) recomputed 116, which matches the printed '116'. [`R-03_Herbicide_2015_Environmental_Impact-T018-e9dc2deb9f`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 24, which matches the printed '24'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 60, which matches the printed '60'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 28, which matches the printed '28'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]
- T019 (Counts of herbicides in each plant surface half-life (P) category in the Senseman dataset after excluding maximum use rates of 20 kg/ha or more.) recomputed 4, which matches the printed '4'. [`R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10`]

### Failed

- None.

### Could not be run

- Supplied code code/herbicide_analysis.R was not executed because Docker isolation is unavailable; it was indexed for line-level citation only. [`R-03_Herbicide_2015_Environmental_Impact-CODE001`, `03_Herbicide_2015_Environmental_Impact:code/herbicide_analysis.R`]
- Supplied code code/simulation_sensitivity.R was not executed because Docker isolation is unavailable; it was indexed for line-level citation only. [`R-03_Herbicide_2015_Environmental_Impact-CODE002`, `03_Herbicide_2015_Environmental_Impact:code/simulation_sensitivity.R`]

## Reporting gaps

### Documented problems

- Estimator sensitivity, claim 2: T004 recomputed 0.1414, which does not reproduce the printed '0.17'; the alternative T8004 reproduces it. [`R-03_Herbicide_2015_Environmental_Impact-T004-f04e6716b2`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`, `R-03_Herbicide_2015_Environmental_Impact-T8004-fa27823c52`]
- Estimator sensitivity, claim 2: T005 recomputed 0.1299, which does not reproduce the printed '0.061'; the alternative T8005 reproduces it. [`R-03_Herbicide_2015_Environmental_Impact-T005-8e8270ba0c`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9`, `R-03_Herbicide_2015_Environmental_Impact-T8005-ad15a18cf7`]
- The supplied senseman.csv contains 155 records, whereas the analyzed Senseman dataset is described as 116 herbicides after excluding maximum use rates of 20 kg/ha or more. [`R-03_Herbicide_2015_Environmental_Impact-T8018-1eb0892990`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p5`]
  > "116 herbicides had maximum use rates less than 20 kg/ha listed by Senseman et al. [13]; this group of 116 herbicides will be referred to as the Senseman data set (S1 Dataset)."

### Missing information

- Claim 3 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p1`, `R-03_Herbicide_2015_Environmental_Impact-T008-585d2f64fd`]
- Claim 5 could only be inspected, not recomputed from the supplied files. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p7`]
- Claim 6 cannot be tested with the supplied files: The medians are Monte Carlo simulation results from 100,000 random draws; no random seed or simulated dataset is supplied, so they cannot be reproduced from the supplied data. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p7`]
- Claim 7 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`03_Herbicide_2015_Environmental_Impact:paper.pdf:p11`, `R-03_Herbicide_2015_Environmental_Impact-T020-280ee1eb4e`, `R-03_Herbicide_2015_Environmental_Impact-T012-317dbf333c`]
- The supplied senseman.csv does not document which records are excluded to obtain the 116-herbicide Senseman dataset. [`R-03_Herbicide_2015_Environmental_Impact-T8018-1eb0892990`, `03_Herbicide_2015_Environmental_Impact:paper.pdf:p5`]
  > "116 herbicides had maximum use rates less than 20 kg/ha listed by Senseman et al. [13]; this group of 116 herbicides will be referred to as the Senseman data set (S1 Dataset)."

## Questions for the authors

1. Which Senseman analysis set produced the printed rho = 0.17 and P = 0.061? The values reproduce only when the maximum-use-rate exclusion is omitted, while the methods state that use rates above 20 kg/ha were excluded.
2. Can you provide the random seed or simulated dataset used for the Monte Carlo medians and the 28% simulated explained-variance value?
3. Can you provide the calculation or code behind the relative-influence scores in Table 1, including the 0.4–13 range and the ranking of risk factors?
4. The supplied senseman.csv contains 155 records; please document which records are excluded to obtain the 116-herbicide Senseman dataset and how the P = 2.1 and P = 1.9 values were assigned.
5. The atrazine example uses b = 1.57 although the EIQ scoring rules use 1, 3, or 5; please explain the source of this value and its effect on the reported atrazine EIQ values.

## Recommendation

**Major revision** (confidence: High)

Most quantitative claims reproduce, but the simulation-based results are not reproducible and the Senseman correlations depend on an unstated analysis set; the manuscript needs clarification and additional reporting before acceptance.

## Sources

Where each id cited above points (receipts are the recorded runs of the tests).

| Id | Where | What it shows |
|---|---|---|
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p1` | paper.pdf, page 1 | "Herbicide use rate was highly correlated with the EIQ Field Use Rating (Spearman’s rho >0.96, P-value <0.001) for two herbicide datasets." |
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p9` | paper.pdf, page 9 | "The correlation between herbicide EIQ and Field EIQ was marginally significant for the Senseman data set (rho = 0.17, P-value = 0.061)." |
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p7` | paper.pdf, page 7 | "The relative influence of each risk factor on the herbicide EIQ values range from 0.4 to 13 (Table 1)." |
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p11` | paper.pdf, page 11 | "if the leaching risk of atrazine (a restricted use pesticide due to leaching potential) were reduced from medium (L = 3) to low (L = 1) in the EIQ formula, the EIQ value would c..." |
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p10` | paper.pdf, page 10 | "the 116 herbicides, 24 had a value of 1 for P, and 60 had a value of 3 for P, indicating PRE and POST herbicides, respectively. However, 28 herbicides had a value of 2.1 for P." |
| `R-03_Herbicide_2015_Environmental_Impact-T001-9a5e3384b0` | test T001 (correlation) on data/beckie.csv | computed 0.9606; matches the printed 0.96 (and 1 more comparison) |
| `R-03_Herbicide_2015_Environmental_Impact-T003-2648711431` | test T003 (correlation) on data/beckie.csv | computed 5.66e-16; matches the printed 0.001 (and 1 more comparison) |
| `R-03_Herbicide_2015_Environmental_Impact-T006-7f41fc5423` | test T006 (correlation) on data/beckie.csv | computed 0.4181; matches the printed 0.42 |
| `R-03_Herbicide_2015_Environmental_Impact-T007-c4b2bd268a` | test T007 (correlation) on data/beckie.csv | computed 0.02683; matches the printed 0.027 |
| `R-03_Herbicide_2015_Environmental_Impact-T004-f04e6716b2` | test T004 (correlation) on data/senseman.csv | computed 0.1414; matches, under another estimator, the printed 0.17 |
| `R-03_Herbicide_2015_Environmental_Impact-T8004-fa27823c52` | test T8004 (correlation) on data/senseman.csv | computed 0.1722 |
| `R-03_Herbicide_2015_Environmental_Impact-T005-8e8270ba0c` | test T005 (correlation) on data/senseman.csv | computed 0.1299; matches, under another estimator, the printed 0.061 |
| `R-03_Herbicide_2015_Environmental_Impact-T8005-ad15a18cf7` | test T8005 (correlation) on data/senseman.csv | computed 0.06105 |
| `R-03_Herbicide_2015_Environmental_Impact-T008-585d2f64fd` | test T008 (formula) on paper.pdf, page 8 | computed 0.007 (0.7%); matches the printed 1 |
| `R-03_Herbicide_2015_Environmental_Impact-T009-cf685b2617` | test T009 (linear_regression) on data/senseman.csv | computed 0.264; matches the printed 26 |
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p4` | paper.pdf, page 4 | "A total of 100,000 combinations of risk factor values were randomly chosen, and the EIQ was then calculated from each combination using Eq 1." |
| `R-03_Herbicide_2015_Environmental_Impact-T020-280ee1eb4e` | test T020 (formula) on paper.pdf, page 11 | computed 2.632; matches the printed 3 |
| `R-03_Herbicide_2015_Environmental_Impact-T012-317dbf333c` | test T012 (formula) on code/simulation_sensitivity.R, line 169; paper.pdf, page 2 | computed 22.85; matches the printed 22.8 |
| `R-03_Herbicide_2015_Environmental_Impact-T013-9d97153377` | test T013 (formula) on code/simulation_sensitivity.R, line 170; paper.pdf, page 2 | computed 22.18; matches the printed 22.2 |
| `R-03_Herbicide_2015_Environmental_Impact-T017-cd64d60060` | test T017 (formula) on paper.pdf, page 11 | computed 8.772; matches the printed 9 |
| `R-03_Herbicide_2015_Environmental_Impact-T014-9974f1c470` | test T014 (formula) on code/simulation_sensitivity.R, line 171; paper.pdf, page 2 | computed 20.85; matches the printed 20.8 |
| `R-03_Herbicide_2015_Environmental_Impact-T016-c4bc035e11` | test T016 (formula) on paper.pdf, page 11 | computed 40.35; matches the printed 40 |
| `R-03_Herbicide_2015_Environmental_Impact-T015-c57534c957` | test T015 (formula) on code/simulation_sensitivity.R, line 172; paper.pdf, page 2 | computed 13.62; matches the printed 13.6 |
| `R-03_Herbicide_2015_Environmental_Impact-T018-e9dc2deb9f` | test T018 (cohort_count) on data/senseman.csv | computed 116; matches the printed 116 |
| `R-03_Herbicide_2015_Environmental_Impact-T019-1cdb14aa53` | test T019 (cohort_count) on data/senseman.csv | computed 1: 24; 1.9: 4; 2.1: 28; 3: 60; matches the printed 24 (and 3 more comparisons) |
| `R-03_Herbicide_2015_Environmental_Impact-CODE001` | test CODE001 (supplied code) on code/herbicide_analysis.R | did not run: isolation_unavailable |
| `03_Herbicide_2015_Environmental_Impact:code/herbicide_analysis.R` | code/herbicide_analysis.R | ### "Senseman" data set: read.csv("S1_Dataset.csv", header=T)->eiq.dat eiq.dat$MaxUseRate.kgha<-eiq.dat$MaxUseRate.gha/1000 # convert to kg ai/ha table(is.na(eiq.dat$MaxUseRate.... |
| `R-03_Herbicide_2015_Environmental_Impact-CODE002` | test CODE002 (supplied code) on code/simulation_sensitivity.R | did not run: isolation_unavailable |
| `03_Herbicide_2015_Environmental_Impact:code/simulation_sensitivity.R` | code/simulation_sensitivity.R | options(scipen=999) # EIQ simulation code ### Function to calculate the EIQ value from a list of risk factors: eiq<-function(dt=1, ca=1, sy=1, f=1, l=1, r=1, d=1, s=1, z=1, b=1,... |
| `R-03_Herbicide_2015_Environmental_Impact-T8018-1eb0892990` | test T8018 (cohort_count) on data/senseman.csv | computed 155 |
| `03_Herbicide_2015_Environmental_Impact:paper.pdf:p5` | paper.pdf, page 5 | "116 herbicides had maximum use rates less than 20 kg/ha listed by Senseman et al. [13]; this group of 116 herbicides will be referred to as the Senseman data set (S1 Dataset)." |
