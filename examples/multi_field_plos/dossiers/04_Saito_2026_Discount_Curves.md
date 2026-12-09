# Review dossier: 04_Saito_2026_Discount_Curves

**Title:** A multi-agent equilibrium model in an incomplete market with discrete dividends: Applications to long-term discount curves

## Verdict matrix

| Claim | Verdict | Verification scope | Claim location |
|---|---|---|---|
| 1 | Verified | summary-level arithmetic | `04_Saito_2026_Discount_Curves:paper.pdf:p18` |
| 2 | Verified | summary-level arithmetic | `04_Saito_2026_Discount_Curves:paper.pdf:p18` |
| 3 | Verified | summary-level arithmetic | `04_Saito_2026_Discount_Curves:paper.pdf:p18` |
| 4 | Verified | summary-level arithmetic | `04_Saito_2026_Discount_Curves:paper.pdf:p19` |
| 5 | Verified | summary-level arithmetic | `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision` |
| 6 | Verified | summary-level arithmetic | `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision` |
| 7 | Cannot be assessed | not assessable | `04_Saito_2026_Discount_Curves:paper.pdf:p10` |

**Citation check.** 67 statements were checked before this was written. Every statement kept passed the deterministic check (the cited page, cell, line or receipt exists, and its quote and numbers appear there); statements written by the model also passed an entailment check (does the cited evidence support the statement?). 2 failed a check; in response 2 were removed.

## Summary

The paper presents a multi-agent equilibrium model with discrete dividends and reports base, easing, tightening, aggressive, stability, and joint-shock discount rates and insurance prices. It also derives a state price density and yield curve that shifts with the total dividend.

## Main claims

1. In the base case the 100-year discount rate is 4.6%, the death benefit price is 0.093, and the life annuity price is 26.5. [`04_Saito_2026_Discount_Curves:paper.pdf:p18`]
2. Under the easing scenario (βY,3=βY,4=βY,5=-0.035) the 100-year discount rate falls to 3.7%, the death benefit price rises to 0.165, and the life annuity price rises to 34.7. [`04_Saito_2026_Discount_Curves:paper.pdf:p18`]
3. Under the tightening scenario (βY,3=βY,4=βY,5=0.055) the 100-year discount rate rises to 7.3%, the death benefit price falls to 0.027, and the life annuity price falls to 18.1. [`04_Saito_2026_Discount_Curves:paper.pdf:p18`]
4. Shifting agents' views to the aggressive case (a1=1.1, a2=0.1, a3=-0.9) raises the 100-year discount rate to 4.8% and lowers the death benefit price to 0.083 and the life annuity price to 25.4. [`04_Saito_2026_Discount_Curves:paper.pdf:p19`]
5. The stability analysis around the easing case shows the qualitative implications are maintained: the 100-year discount rate is 3.73% at β=-0.030 and 3.69% at β=-0.040, with death benefit prices of 0.160 and 0.169 respectively. [`04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
6. In the joint shock scenarios the 100-year discount rate is 4.0% for easing combined with aggressive expectations and 7.2% for tightening combined with conservative expectations. [`04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
7. The model derives an equilibrium state price density and yield curve that shifts with the total dividend (supply of consumption goods). [`04_Saito_2026_Discount_Curves:paper.pdf:p10`]

## Evidence check

### Claim 1: Verified (summary-level arithmetic)

The base-case dataset S01 reproduces the three reported values at maturity 100: 0.04551 for the yield, 0.09267 for the death benefit price, and 26.49 for the life annuity price, matching the printed 4.6%, 0.093, and 26.5. The maturity label itself was not separately checked, but the central reported values match.

- T001 (Look up the YIELD value at MATURITY=100 in the base-case dataset S01, which is the 100-year discount rate.) recomputed 0.04551, which matches the printed '4.6%'. [`R-04_Saito_2026_Discount_Curves-T001-2bdc876bdd`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T002 (Look up the DBPRICE value at MATURITY=100 in the base-case dataset S01, the death benefit price.) recomputed 0.09267, which matches the printed '0.093'. [`R-04_Saito_2026_Discount_Curves-T002-e54ac060b5`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T003 (Look up the ANNUITYPRICE value at MATURITY=100 in the base-case dataset S01, the life annuity price.) recomputed 26.49, which matches the printed '26.5'. [`R-04_Saito_2026_Discount_Curves-T003-da5fc4772c`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- The base-case dataset S01 yields 0.04551, 0.09267, and 26.49 at maturity 100, matching the printed 4.6%, 0.093, and 26.5. [`R-04_Saito_2026_Discount_Curves-T001-2bdc876bdd`, `R-04_Saito_2026_Discount_Curves-T002-e54ac060b5`, `R-04_Saito_2026_Discount_Curves-T003-da5fc4772c`]
- Tests: T001, T002, T003

### Claim 2: Verified (summary-level arithmetic)

The easing-case dataset S02 reproduces the three reported values at maturity 100: 0.03709 for the yield, 0.1646 for the death benefit price, and 34.7 for the life annuity price, matching the printed 3.7%, 0.165, and 34.7. The parameter indices and maturity label were not separately checked, but the central reported values match.

- T004 (Look up the YIELD value at MATURITY=100 in the easing-case dataset S02.) recomputed 0.03709, which matches the printed '3.7%'. [`R-04_Saito_2026_Discount_Curves-T004-88798a7878`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T005 (Look up the DBPRICE value at MATURITY=100 in the easing-case dataset S02.) recomputed 0.1646, which matches the printed '0.165'. [`R-04_Saito_2026_Discount_Curves-T005-9af30dad4a`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T006 (Look up the ANNUITYPRICE value at MATURITY=100 in the easing-case dataset S02.) recomputed 34.7, which matches the printed '34.7'. [`R-04_Saito_2026_Discount_Curves-T006-4d62e62fdc`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- The easing-case dataset S02 yields 0.03709, 0.1646, and 34.7 at maturity 100, matching the printed 3.7%, 0.165, and 34.7. [`R-04_Saito_2026_Discount_Curves-T004-88798a7878`, `R-04_Saito_2026_Discount_Curves-T005-9af30dad4a`, `R-04_Saito_2026_Discount_Curves-T006-4d62e62fdc`]
- Tests: T004, T005, T006

### Claim 3: Verified (summary-level arithmetic)

The tightening-case dataset S03 reproduces the three reported values at maturity 100: 0.0733 for the yield, 0.02744 for the death benefit price, and 18.08 for the life annuity price, matching the printed 7.3%, 0.027, and 18.1. The parameter indices and maturity label were not separately checked, but the central reported values match.

- T007 (Look up the YIELD value at MATURITY=100 in the tightening-case dataset S03.) recomputed 0.0733, which matches the printed '7.3%'. [`R-04_Saito_2026_Discount_Curves-T007-ddfc0857d4`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T008 (Look up the DBPRICE value at MATURITY=100 in the tightening-case dataset S03.) recomputed 0.02744, which matches the printed '0.027'. [`R-04_Saito_2026_Discount_Curves-T008-db1ab7d037`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T009 (Look up the ANNUITYPRICE value at MATURITY=100 in the tightening-case dataset S03.) recomputed 18.08, which matches the printed '18.1'. [`R-04_Saito_2026_Discount_Curves-T009-091a0d0fc7`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- The tightening-case dataset S03 yields 0.0733, 0.02744, and 18.08 at maturity 100, matching the printed 7.3%, 0.027, and 18.1. [`R-04_Saito_2026_Discount_Curves-T007-ddfc0857d4`, `R-04_Saito_2026_Discount_Curves-T008-db1ab7d037`, `R-04_Saito_2026_Discount_Curves-T009-091a0d0fc7`]
- Tests: T007, T008, T009

### Claim 4: Verified (summary-level arithmetic)

The aggressive-case dataset S04 reproduces the three reported values at maturity 100: 0.04776 for the yield, 0.0832 for the death benefit price, and 25.4 for the life annuity price, matching the printed 4.8%, 0.083, and 25.4. The parameter values and maturity label were not separately checked, but the central reported values match.

- T010 (Look up the YIELD value at MATURITY=100 in the aggressive-case dataset S04.) recomputed 0.04776, which matches the printed '4.8%'. [`R-04_Saito_2026_Discount_Curves-T010-2a9465379f`, `04_Saito_2026_Discount_Curves:paper.pdf:p19`]
- T011 (Look up the DBPRICE value at MATURITY=100 in the aggressive-case dataset S04.) recomputed 0.0832, which matches the printed '0.083'. [`R-04_Saito_2026_Discount_Curves-T011-0372b6a2dc`, `04_Saito_2026_Discount_Curves:paper.pdf:p19`]
- T012 (Look up the ANNUITYPRICE value at MATURITY=100 in the aggressive-case dataset S04.) recomputed 25.4, which matches the printed '25.4'. [`R-04_Saito_2026_Discount_Curves-T012-ca2549e4a9`, `04_Saito_2026_Discount_Curves:paper.pdf:p19`]
- The aggressive-case dataset S04 yields 0.04776, 0.0832, and 25.4 at maturity 100, matching the printed 4.8%, 0.083, and 25.4. [`R-04_Saito_2026_Discount_Curves-T010-2a9465379f`, `R-04_Saito_2026_Discount_Curves-T011-0372b6a2dc`, `R-04_Saito_2026_Discount_Curves-T012-ca2549e4a9`]
- Tests: T010, T011, T012

### Claim 5: Verified (summary-level arithmetic)

The stability datasets S05 and S06 reproduce the claim's stated 100-year rates and death benefit prices: 0.03734 and 0.0369 for the rates, and 0.1596 and 0.1689 for the death benefit prices, matching 3.73%, 3.69%, 0.160, and 0.169. The same S05 value does not round to the adjacent 3.71% easing entry in the table, which is a separate rounding inconsistency rather than a failure of the stated stability result.

- T013 (Look up the YIELD value at MATURITY=100 in the stability dataset S05 (β=-0.030).) recomputed 0.03734, which is close to, but does not round exactly to, the printed '3.71%'. [`R-04_Saito_2026_Discount_Curves-T013-3142271a03`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T013 (Look up the YIELD value at MATURITY=100 in the stability dataset S05 (β=-0.030).) recomputed 0.03734, which matches the printed '3.73%'. [`R-04_Saito_2026_Discount_Curves-T013-3142271a03`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T014 (Look up the YIELD value at MATURITY=100 in the stability dataset S06 (β=-0.040).) recomputed 0.0369, which matches the printed '3.69%'. [`R-04_Saito_2026_Discount_Curves-T014-362d7e7201`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T017 (Look up the DBPRICE value at MATURITY=100 in the stability dataset S05 (β=-0.030).) recomputed 0.1596, which matches the printed '0.160'. [`R-04_Saito_2026_Discount_Curves-T017-bb8483ad06`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T018 (Look up the DBPRICE value at MATURITY=100 in the stability dataset S06 (β=-0.040).) recomputed 0.1689, which matches the printed '0.169'. [`R-04_Saito_2026_Discount_Curves-T018-4aa6ed3074`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- The stability datasets S05 and S06 yield 0.03734 and 0.0369 for the 100-year rate and 0.1596 and 0.1689 for the death benefit price, matching the stated 3.73%, 3.69%, 0.160, and 0.169; the S05 value does not round to the adjacent 3.71% easing entry. [`R-04_Saito_2026_Discount_Curves-T013-3142271a03`, `R-04_Saito_2026_Discount_Curves-T014-362d7e7201`, `R-04_Saito_2026_Discount_Curves-T017-bb8483ad06`, `R-04_Saito_2026_Discount_Curves-T018-4aa6ed3074`]
- Tests: T013, T014, T017, T018

### Claim 6: Verified (summary-level arithmetic)

The joint-shock datasets reproduce the two reported 100-year discount rates: S08 yields 0.03968 for easing combined with aggressive expectations, matching 4.0%, and S07 yields 0.07181 for tightening combined with conservative expectations, matching 7.2%. The maturity label was not separately checked, but the central reported values match.

- T015 (Look up the YIELD value at MATURITY=100 in the easing-aggressive joint dataset S08.) recomputed 0.03968, which matches the printed '4.0%'. [`R-04_Saito_2026_Discount_Curves-T015-70138194c1`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T016 (Look up the YIELD value at MATURITY=100 in the tightening-conservative joint dataset S07.) recomputed 0.07181, which matches the printed '7.2%'. [`R-04_Saito_2026_Discount_Curves-T016-6483b5d8c5`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- The joint-shock datasets S08 and S07 yield 0.03968 and 0.07181 at maturity 100, matching the printed 4.0% and 7.2%. [`R-04_Saito_2026_Discount_Curves-T015-70138194c1`, `R-04_Saito_2026_Discount_Curves-T016-6483b5d8c5`]
- Tests: T015, T016

### Claim 7: Cannot be assessed (not assessable)

The claim is a theoretical derivation of the state price density and yield curve; the paper states that the yield curve shifts with total dividend, but no numerical or observation-level test is available to recompute it.

- The paper states that the yield curve shifts in accordance with the total dividend, as indicated by the derived yield expression. [`04_Saito_2026_Discount_Curves:paper.pdf:p10`]
  > "As (24) indicates, the yield curve shifts in accordance with the total dividend."

## Data and code check

### Verified

- T001 (Look up the YIELD value at MATURITY=100 in the base-case dataset S01, which is the 100-year discount rate.) recomputed 0.04551, which matches the printed '4.6%'. [`R-04_Saito_2026_Discount_Curves-T001-2bdc876bdd`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T002 (Look up the DBPRICE value at MATURITY=100 in the base-case dataset S01, the death benefit price.) recomputed 0.09267, which matches the printed '0.093'. [`R-04_Saito_2026_Discount_Curves-T002-e54ac060b5`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T003 (Look up the ANNUITYPRICE value at MATURITY=100 in the base-case dataset S01, the life annuity price.) recomputed 26.49, which matches the printed '26.5'. [`R-04_Saito_2026_Discount_Curves-T003-da5fc4772c`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T004 (Look up the YIELD value at MATURITY=100 in the easing-case dataset S02.) recomputed 0.03709, which matches the printed '3.7%'. [`R-04_Saito_2026_Discount_Curves-T004-88798a7878`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T005 (Look up the DBPRICE value at MATURITY=100 in the easing-case dataset S02.) recomputed 0.1646, which matches the printed '0.165'. [`R-04_Saito_2026_Discount_Curves-T005-9af30dad4a`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T006 (Look up the ANNUITYPRICE value at MATURITY=100 in the easing-case dataset S02.) recomputed 34.7, which matches the printed '34.7'. [`R-04_Saito_2026_Discount_Curves-T006-4d62e62fdc`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T007 (Look up the YIELD value at MATURITY=100 in the tightening-case dataset S03.) recomputed 0.0733, which matches the printed '7.3%'. [`R-04_Saito_2026_Discount_Curves-T007-ddfc0857d4`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T008 (Look up the DBPRICE value at MATURITY=100 in the tightening-case dataset S03.) recomputed 0.02744, which matches the printed '0.027'. [`R-04_Saito_2026_Discount_Curves-T008-db1ab7d037`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T009 (Look up the ANNUITYPRICE value at MATURITY=100 in the tightening-case dataset S03.) recomputed 18.08, which matches the printed '18.1'. [`R-04_Saito_2026_Discount_Curves-T009-091a0d0fc7`, `04_Saito_2026_Discount_Curves:paper.pdf:p18`]
- T010 (Look up the YIELD value at MATURITY=100 in the aggressive-case dataset S04.) recomputed 0.04776, which matches the printed '4.8%'. [`R-04_Saito_2026_Discount_Curves-T010-2a9465379f`, `04_Saito_2026_Discount_Curves:paper.pdf:p19`]
- T011 (Look up the DBPRICE value at MATURITY=100 in the aggressive-case dataset S04.) recomputed 0.0832, which matches the printed '0.083'. [`R-04_Saito_2026_Discount_Curves-T011-0372b6a2dc`, `04_Saito_2026_Discount_Curves:paper.pdf:p19`]
- T012 (Look up the ANNUITYPRICE value at MATURITY=100 in the aggressive-case dataset S04.) recomputed 25.4, which matches the printed '25.4'. [`R-04_Saito_2026_Discount_Curves-T012-ca2549e4a9`, `04_Saito_2026_Discount_Curves:paper.pdf:p19`]
- T013 (Look up the YIELD value at MATURITY=100 in the stability dataset S05 (β=-0.030).) recomputed 0.03734, which is close to, but does not round exactly to, the printed '3.71%'. [`R-04_Saito_2026_Discount_Curves-T013-3142271a03`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T013 (Look up the YIELD value at MATURITY=100 in the stability dataset S05 (β=-0.030).) recomputed 0.03734, which matches the printed '3.73%'. [`R-04_Saito_2026_Discount_Curves-T013-3142271a03`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T014 (Look up the YIELD value at MATURITY=100 in the stability dataset S06 (β=-0.040).) recomputed 0.0369, which matches the printed '3.69%'. [`R-04_Saito_2026_Discount_Curves-T014-362d7e7201`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T017 (Look up the DBPRICE value at MATURITY=100 in the stability dataset S05 (β=-0.030).) recomputed 0.1596, which matches the printed '0.160'. [`R-04_Saito_2026_Discount_Curves-T017-bb8483ad06`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T018 (Look up the DBPRICE value at MATURITY=100 in the stability dataset S06 (β=-0.040).) recomputed 0.1689, which matches the printed '0.169'. [`R-04_Saito_2026_Discount_Curves-T018-4aa6ed3074`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T015 (Look up the YIELD value at MATURITY=100 in the easing-aggressive joint dataset S08.) recomputed 0.03968, which matches the printed '4.0%'. [`R-04_Saito_2026_Discount_Curves-T015-70138194c1`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]
- T016 (Look up the YIELD value at MATURITY=100 in the tightening-conservative joint dataset S07.) recomputed 0.07181, which matches the printed '7.2%'. [`R-04_Saito_2026_Discount_Curves-T016-6483b5d8c5`, `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`]

### Failed

- None.

### Could not be run

- Supplied code code/numerical_examples.py was not executed because Docker isolation is unavailable; it was indexed for line-level citation only. [`R-04_Saito_2026_Discount_Curves-CODE001`, `04_Saito_2026_Discount_Curves:code/numerical_examples.py`]

## Reporting gaps

### Documented problems

- The parameters are said to be calibrated to historical market movements, but no estimation procedure, data series, or goodness-of-fit is reported, so the calibration claims cannot be verified. [`04_Saito_2026_Discount_Curves:paper.pdf:p14`]
  > "Although the parameters are not determined by statistical estimation from empirical data, they are selected either to reflect major historical market movements or to fall within ranges commonly used in market practice"
- The mapping from an observed 1.4% decline in the 30-year yield to a drift shift of -0.045 is asserted without any supporting calculation or sensitivity evidence. [`04_Saito_2026_Discount_Curves:paper.pdf:p15`]
  > "the 1.4% decline in the 30-year yield during the 2013-2016 QQE period corresponds to a shift of approximately -0.045 in these drift parameters"

### Missing information

- Claim 1 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`04_Saito_2026_Discount_Curves:paper.pdf:p18`, `R-04_Saito_2026_Discount_Curves-T001-2bdc876bdd`, `R-04_Saito_2026_Discount_Curves-T002-e54ac060b5`]
- Claim 2 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`04_Saito_2026_Discount_Curves:paper.pdf:p18`, `R-04_Saito_2026_Discount_Curves-T004-88798a7878`, `R-04_Saito_2026_Discount_Curves-T005-9af30dad4a`]
- Claim 3 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`04_Saito_2026_Discount_Curves:paper.pdf:p18`, `R-04_Saito_2026_Discount_Curves-T007-ddfc0857d4`, `R-04_Saito_2026_Discount_Curves-T008-db1ab7d037`]
- Claim 4 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`04_Saito_2026_Discount_Curves:paper.pdf:p19`, `R-04_Saito_2026_Discount_Curves-T010-2a9465379f`, `R-04_Saito_2026_Discount_Curves-T011-0372b6a2dc`]
- Claim 5 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`, `R-04_Saito_2026_Discount_Curves-T013-3142271a03`]
- Claim 6 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`04_Saito_2026_Discount_Curves:paper.pdf:p20:vision`, `R-04_Saito_2026_Discount_Curves-T015-70138194c1`, `R-04_Saito_2026_Discount_Curves-T016-6483b5d8c5`]
- Claim 7 cannot be tested with the supplied files: Theoretical derivation of the state price density and yield curve; no observation-level data or printed numerical estimate to recompute. [`04_Saito_2026_Discount_Curves:paper.pdf:p10`]
- The paper should state the exact mortality schedule used in the numerical pricing, because the text gives a piecewise schedule that includes 4.8% for 80-90 and 40% for 90-100. [`04_Saito_2026_Discount_Curves:paper.pdf:p15`]
  > "4.8% for 80-90, and 40% for 90-100"
- The paper says parameters are not determined by statistical estimation but are selected to reflect historical market movements, without reporting the data series or estimation procedure behind the calibration. [`04_Saito_2026_Discount_Curves:paper.pdf:p14`]
  > "Although the parameters are not determined by statistical estimation from empirical data, they are selected either to reflect major historical market movements or to fall within ranges commonly used in market practice, and to provide economically meaningful illustrative values for the numerical anal"

## Questions for the authors

1. Which mortality schedule was used in the numerical pricing: the schedule on p15 with 4.8% for ages 80-90 and 40% for ages 90-100, or the schedule described in the pricing section and code?
2. How were the drift shifts and expectation shifts calibrated from the cited historical yield movements, and can you provide the data series and estimation steps?
3. Why does the easing-case 100-year rate appear as 3.7% in Table 1 and 3.71% in Table 3, while the supplied S05 dataset yields 3.73%?
4. Can you report Monte Carlo standard errors or path-count sensitivity for the simulated prices and yields?
5. Can you clarify the mapping between the supplied scenario datasets S01-S08 and the tables and scenarios in the paper?

## Recommendation

**Minor revision** (confidence: High)

The core numerical claims reproduce from the supplied scenario datasets; the remaining issues are reporting and calibration ambiguities rather than failed results.

## Sources

Where each id cited above points (receipts are the recorded runs of the tests).

| Id | Where | What it shows |
|---|---|---|
| `04_Saito_2026_Discount_Curves:paper.pdf:p18` | paper.pdf, page 18 |  |
| `04_Saito_2026_Discount_Curves:paper.pdf:p19` | paper.pdf, page 19 |  |
| `04_Saito_2026_Discount_Curves:paper.pdf:p20:vision` | paper.pdf, page 20 (transcribed from the page image) |  |
| `04_Saito_2026_Discount_Curves:paper.pdf:p10` | paper.pdf, page 10 | "As (24) indicates, the yield curve shifts in accordance with the total dividend." |
| `R-04_Saito_2026_Discount_Curves-T001-2bdc876bdd` | test T001 (lookup_value) on data/S01_dataset.csv | computed 0.04551; matches the printed 4.6 |
| `R-04_Saito_2026_Discount_Curves-T002-e54ac060b5` | test T002 (lookup_value) on data/S01_dataset.csv | computed 0.09267; matches the printed 0.093 |
| `R-04_Saito_2026_Discount_Curves-T003-da5fc4772c` | test T003 (lookup_value) on data/S01_dataset.csv | computed 26.49; matches the printed 26.5 |
| `R-04_Saito_2026_Discount_Curves-T004-88798a7878` | test T004 (lookup_value) on data/S02_dataset.csv | computed 0.03709; matches the printed 3.7 |
| `R-04_Saito_2026_Discount_Curves-T005-9af30dad4a` | test T005 (lookup_value) on data/S02_dataset.csv | computed 0.1646; matches the printed 0.165 |
| `R-04_Saito_2026_Discount_Curves-T006-4d62e62fdc` | test T006 (lookup_value) on data/S02_dataset.csv | computed 34.7; matches the printed 34.7 |
| `R-04_Saito_2026_Discount_Curves-T007-ddfc0857d4` | test T007 (lookup_value) on data/S03_dataset.csv | computed 0.0733; matches the printed 7.3 |
| `R-04_Saito_2026_Discount_Curves-T008-db1ab7d037` | test T008 (lookup_value) on data/S03_dataset.csv | computed 0.02744; matches the printed 0.027 |
| `R-04_Saito_2026_Discount_Curves-T009-091a0d0fc7` | test T009 (lookup_value) on data/S03_dataset.csv | computed 18.08; matches the printed 18.1 |
| `R-04_Saito_2026_Discount_Curves-T010-2a9465379f` | test T010 (lookup_value) on data/S04_dataset.csv | computed 0.04776; matches the printed 4.8 |
| `R-04_Saito_2026_Discount_Curves-T011-0372b6a2dc` | test T011 (lookup_value) on data/S04_dataset.csv | computed 0.0832; matches the printed 0.083 |
| `R-04_Saito_2026_Discount_Curves-T012-ca2549e4a9` | test T012 (lookup_value) on data/S04_dataset.csv | computed 25.4; matches the printed 25.4 |
| `R-04_Saito_2026_Discount_Curves-T013-3142271a03` | test T013 (lookup_value) on data/S05_dataset.csv | computed 0.03734; matches the printed 3.71 (and 1 more comparison) |
| `R-04_Saito_2026_Discount_Curves-T014-362d7e7201` | test T014 (lookup_value) on data/S06_dataset.csv | computed 0.0369; matches the printed 3.69 |
| `R-04_Saito_2026_Discount_Curves-T017-bb8483ad06` | test T017 (lookup_value) on data/S05_dataset.csv | computed 0.1596; matches the printed 0.16 |
| `R-04_Saito_2026_Discount_Curves-T018-4aa6ed3074` | test T018 (lookup_value) on data/S06_dataset.csv | computed 0.1689; matches the printed 0.169 |
| `R-04_Saito_2026_Discount_Curves-T015-70138194c1` | test T015 (lookup_value) on data/S08_dataset.csv | computed 0.03968; matches the printed 4 |
| `R-04_Saito_2026_Discount_Curves-T016-6483b5d8c5` | test T016 (lookup_value) on data/S07_dataset.csv | computed 0.07181; matches the printed 7.2 |
| `R-04_Saito_2026_Discount_Curves-CODE001` | test CODE001 (supplied code) on code/numerical_examples.py | did not run: isolation_unavailable |
| `04_Saito_2026_Discount_Curves:code/numerical_examples.py` | code/numerical_examples.py | import numpy as np SEED = 53 NPATH = 100000 # for main simulation NTIMESTEP = 10 MATURITYMAX = 100 DMATURITYMAX = 100 rng = np.random.default_rng(SEED) # Parameter settings x0 =... |
| `04_Saito_2026_Discount_Curves:paper.pdf:p14` | paper.pdf, page 14 | "Although the parameters are not determined by statistical estimation from empirical data, they are selected either to reflect major historical market movements or to fall within..." |
| `04_Saito_2026_Discount_Curves:paper.pdf:p15` | paper.pdf, page 15 | "the 1.4% decline in the 30-year yield during the 2013-2016 QQE period corresponds to a shift of approximately -0.045 in these drift parameters" |
