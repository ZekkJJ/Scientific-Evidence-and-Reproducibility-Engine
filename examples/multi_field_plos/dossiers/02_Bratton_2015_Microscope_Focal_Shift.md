# Review dossier: 02_Bratton_2015_Microscope_Focal_Shift

**Title:** Simple Experimental Methods for Determining the Apparent Focal Shift in a Microscope System

## Verdict matrix

| Claim | Verdict | Verification scope | Claim location |
|---|---|---|---|
| 1 | Verified | raw-data reproduction | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1` |
| 2 | Verified | raw-data reproduction | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p4` |
| 3 | Cannot be assessed | not assessable | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5` |
| 4 | Cannot be assessed | not assessable | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5` |
| 5 | Cannot be assessed | not assessable | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p6` |
| 6 | Cannot be assessed | raw-data reproduction | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10` |
| 7 | Cannot be assessed | summary-level arithmetic | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8` |
| 8 | Cannot be assessed | static inspection only | `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p9` |

**Citation check.** 63 statements were checked before this was written. Every statement kept passed the deterministic check (the cited page, cell, line or receipt exists, and its quote and numbers appear there); statements written by the model also passed an entailment check (does the cited evidence support the statement?). 5 failed a check; in response 2 were removed; 3 passages were rewritten from the computation receipts.

## Summary

Simple Experimental Methods for Determining the Apparent Focal Shift in a Microscope System. The paper claims: For a 1.49-NA objective imaging 0-1.5 μm into water, the relative focal shift is 0.57 ± 0.02, significantly smaller than the n2/n1 approximation of 0.88. The multiBead method gives a relative focal shift αmultiBead = 0.57 ± 0.02 for the system. The xz-slice method on 1 μm ring-stained spheres gives αringSphere = 0.59 ± 0.02. Applying the stretched-circle fit to membrane-stained E. coli cells gives αcellMembrane = 0.52 ± 0.04. The root mean squared deviation between the surface and the data was about 0.001. All three methods give similar estimates of about 0.57 for the 1.49-NA objective in water, as summarized in Table 2 (n2/n1 0.88, theory 0.73, polynomial 0.59, multiple bead 0.60 ± 0.03, ring-stain 0.59 ± 0.02, rod cells 0.52 ± 0.04). The width of the bead-position distribution is 20-40 nm ...

## Main claims

1. For a 1.49-NA objective imaging 0-1.5 μm into water, the relative focal shift is 0.57 ± 0.02, significantly smaller than the n2/n1 approximation of 0.88. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
2. In our system, αmultiBead = 0.57 [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p4`]
3. The xz-slice method on 1 μm ring-stained spheres gives αringSphere = 0.59 ± 0.02. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
4. Applying the stretched-circle fit to membrane-stained E. coli cells gives αcellMembrane = 0.52 ± 0.04. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
5. The root mean squared deviation between the surface and the data was about 0.001. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p6`]
6. All three methods give similar estimates of about 0.57 for the 1.49-NA objective in water, as summarized in Table 2 (n2/n1 0.88, theory 0.73, polynomial 0.59, multiple bead 0.60 ± 0.03, ring-stain 0.59 ± 0.02, rod cells 0.52 ± 0.04). [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
7. The width of the bead-position distribution is 20-40 nm for the smallest beads and increases with bead size, with position determination typically better than 50 nm. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`]
8. As the numerical aperture of the objective decreases, the measured focal shift increases. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p9`]

## Evidence check

### Claim 1: Verified (raw-data reproduction)

The central estimate and comparison were recomputed: the S05 through-origin regression slope is 0.5683, matching the printed 0.57, and the ratio of the printed refractive indices 1.33 and 1.51 is 0.8808, matching 0.88. The slope standard error is 0.01256, close to but not exactly the printed 0.02. The NA 1.49 and the 0-1.5 μm range were not independently recomputed.

- T001 (Through-origin linear regression of real-space bead-pair motion on observed sample offset in S05, whose slope is the multiBead relative focal shift α.) recomputed 0.5683, which matches the printed '0.57'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
- T002 (Standard error of the through-origin slope from the same S05 regression, giving the uncertainty on αmultiBead.) recomputed 0.01256, which is close to, but does not round exactly to, the printed '0.02'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
- T003 (Ratio of the printed refractive indices n2 = 1.33 and n1 = 1.51, the paraxial n2/n1 approximation.) recomputed 0.8808, which matches the printed '0.88'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T003-09cc40a614`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
- The paper reports a relative focal shift of 0.57 ± 0.02 for a 1.49-NA objective over 0-1.5 μm into water and compares it with the n2/n1 approximation of 0.88. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
  > "For distances 0-1.5 μm into an aqueous environment, our 1.49-NA objective has a relative focal shift of 0.57 ± 0.02, significantly smaller than the simple n2/n1 approximation of 0.88."
- The S05 through-origin regression slope is 0.5683, which rounds to the printed 0.57. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`]
- The ratio of the printed refractive indices 1.33 and 1.51 is 0.8808, which rounds to the printed 0.88. [`R-02_Bratton_2015_Microscope_Focal_Shift-T003-09cc40a614`]
- The standard error of the S05 slope is 0.01256, close to but not rounding to the printed 0.02. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`]
- Tests: T001, T002, T003

### Claim 2: Verified (raw-data reproduction)

The multiBead α is the slope of the S05 through-origin regression; that slope is 0.5683, matching the printed 0.57. The slope standard error is 0.01256, close to but not exactly the printed 0.02.

- T001 (Through-origin linear regression of real-space bead-pair motion on observed sample offset in S05, whose slope is the multiBead relative focal shift α.) recomputed 0.5683, which matches the printed '0.57'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p4`]
- T002 (Standard error of the through-origin slope from the same S05 regression, giving the uncertainty on αmultiBead.) recomputed 0.01256, which is close to, but does not round exactly to, the printed '0.02'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
- The paper reports αmultiBead = 0.57 for the system. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p4`]
  > "In our system, αmultiBead = 0.57"
- The S05 through-origin regression slope is 0.5683, which rounds to the printed 0.57. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`]
- The standard error of the S05 slope is 0.01256, close to but not rounding to the printed 0.02. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`]

### Claim 3: Cannot be assessed (not assessable)

The reported αringSphere comes from an active-contour plus stretched-circle fit to xz slices; that geometric fit was not recomputed from the supplied outline coordinates, so the value and its uncertainty were not tested.

- The paper reports αringSphere = 0.59 ±0.02 for 1 μm spheres. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
  > "For our system using 1 μm spheres, αringSphere = 0.59 ±0.02."
- The ring-sphere α is obtained by fitting an active contour with a stretched circle to xz slices. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
  > "To extract the focal shift, the ridge of intensity is fit using an active contour method [12]. A stretched circle yields a good fit to the points of this active contour r 2 =(x - x0) 2 +(α(z - z0))2 ."

### Claim 4: Cannot be assessed (not assessable)

The reported αcellMembrane comes from an active-contour plus stretched-circle fit to the cell outline; that fit was not recomputed from the supplied coordinates, so the value and its uncertainty were not tested.

- The paper reports αcellMembrane = 0.52±0.04 using the same stretched-circle fit to an xz slice. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
  > "Using the same stretched circle fit to an xz slice, αcellMembrane = 0.52±0.04."
- The cell-membrane α uses the same active-contour and stretched-circle fitting procedure as the ring-stain spheres. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
  > "To extract the focal shift, the ridge of intensity is fit using an active contour method [12]. A stretched circle yields a good fit to the points of this active contour r 2 =(x - x0) 2 +(α(z - z0))2 ."

### Claim 5: Cannot be assessed (not assessable)

The paper reports an RMSD of about 0.001 for the polynomial surface and a 0.0065 RMSD and 0.0110 maximal difference between the two wavelength surfaces, but reproducing these requires a two-dimensional order-six polynomial fit and two-wavelength theory recomputation that was not performed.

- The paper reports that the polynomial surface has an RMSD of about 0.001. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p6`]
  > "The root mean squared deviation between the surface and the data was about 0.001."
- The paper reports that the two wavelength surfaces differ by an RMSD of 0.0065 and a maximal absolute difference of 0.0110. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`]
  > "These two surfaces (α486 and α646) are similar with an root mean squared difference of 0.0065 and a maximal absolute difference of 0.0110."

### Claim 6: Cannot be assessed (raw-data reproduction)

The multiple-bead entry was checked: S11 gives 0.5969, matching 0.60, and its uncertainty 0.0289 matches 0.03. The ring-stain 0.59 ±0.02, rod-cell 0.52 ±0.04, polynomial 0.59 and theory 0.73 entries that carry the 'all three methods' comparison were not recomputed, so the central similarity comparison is not established.

- T001 (Through-origin linear regression of real-space bead-pair motion on observed sample offset in S05, whose slope is the multiBead relative focal shift α.) recomputed 0.5683, which matches the printed '0.57'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T003 (Ratio of the printed refractive indices n2 = 1.33 and n1 = 1.51, the paraxial n2/n1 approximation.) recomputed 0.8808, which matches the printed '0.88'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T003-09cc40a614`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T004 (Look up the multiBead focal shift measured for the 1.49-NA objective in S11.) recomputed 0.5969, which matches the printed '0.60'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T004-efca88ee90`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T005 recomputed 0.0289, which matches the printed '0.03'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T005-a6792ae836`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- The paper states that all three methods produce very similar estimates of about 0.57 for the 1.49 NA objective imaging into water. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
  > "All three methods presented here produce very similar estimates of about 0.57 for the apparent focal shift of a 1.49 NA objective imaging into water (Table 2)."
- Table 2 lists multiple bead sizes at 0.60 ± 0.03, ring-stain beads at 0.59 ± 0.02, and single rod-like cells at 0.52 ± 0.04. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
  > "Multiple bead sizes 0.60 ± 0.03 + ++ Cross sections: ring-stain beads 0.59 ± 0.02 - ++ Cross sections: single rod-like cells 0.52 ± 0.04 - - ++"
- The S11 lookup gives 0.5969, which rounds to the printed 0.60. [`R-02_Bratton_2015_Microscope_Focal_Shift-T004-efca88ee90`]
- The S11 lookup gives 0.0289, which rounds to the printed 0.03. [`R-02_Bratton_2015_Microscope_Focal_Shift-T005-a6792ae836`]
- Tests: T004, T005, T101

### Claim 7: Cannot be assessed (summary-level arithmetic)

Only a bound check was performed: S06 gives 0.0326, which is below the printed 40 nm upper bound. The lower bound 20 nm, the stated increase with bead size, and the 50 nm position-determination figure were not recomputed, so the pattern is not established.

- T006 recomputed 0.0326, which is within the printed bound '40'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T006-6efa2d9306`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`]
- The paper reports that the bead-position distribution width is 20-40 nm for the smallest beads and increases with bead size. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`]
  > "This width, 20-40 nm for the smallest beads, increases as the beads increase in size."
- The paper reports that position determination is typically better than 50 nm. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`]
  > "Assuming an entirely monodisperse population of beads as a worse case estimate, our position determination is typically better than 50 nm."
- The S06 lookup gives 0.0326, which satisfies the printed 40 nm upper bound. [`R-02_Bratton_2015_Microscope_Focal_Shift-T006-6efa2d9306`]
- Tests: T006

### Claim 8: Cannot be assessed (static inspection only)

The direction is stated in the text, but no reported focal-shift value was compared; a correlation of -0.8224 was computed from S11 without a printed-value comparison, so the stated NA trend was not established by a reported-value check.

- The paper states that as numerical aperture goes down, focal shift goes up. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p9`]
  > "As the numerical aperture goes down, the focal shift goes up."
- A correlation of -0.8224 was computed from S11. [`R-02_Bratton_2015_Microscope_Focal_Shift-T007-64737e935e`]
- Tests: T007

## Data and code check

### Verified

- T001 (Through-origin linear regression of real-space bead-pair motion on observed sample offset in S05, whose slope is the multiBead relative focal shift α.) recomputed 0.5683, which matches the printed '0.57'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
- T001 (Through-origin linear regression of real-space bead-pair motion on observed sample offset in S05, whose slope is the multiBead relative focal shift α.) recomputed 0.5683, which matches the printed '0.57'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p4`]
- T001 (Through-origin linear regression of real-space bead-pair motion on observed sample offset in S05, whose slope is the multiBead relative focal shift α.) recomputed 0.5683, which matches the printed '0.57'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T002 (Standard error of the through-origin slope from the same S05 regression, giving the uncertainty on αmultiBead.) recomputed 0.01256, which is close to, but does not round exactly to, the printed '0.02'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
- T002 (Standard error of the through-origin slope from the same S05 regression, giving the uncertainty on αmultiBead.) recomputed 0.01256, which is close to, but does not round exactly to, the printed '0.02'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
- T003 (Ratio of the printed refractive indices n2 = 1.33 and n1 = 1.51, the paraxial n2/n1 approximation.) recomputed 0.8808, which matches the printed '0.88'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T003-09cc40a614`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1`]
- T003 (Ratio of the printed refractive indices n2 = 1.33 and n1 = 1.51, the paraxial n2/n1 approximation.) recomputed 0.8808, which matches the printed '0.88'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T003-09cc40a614`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T004 (Look up the multiBead focal shift measured for the 1.49-NA objective in S11.) recomputed 0.5969, which matches the printed '0.60'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T004-efca88ee90`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T005 recomputed 0.0289, which matches the printed '0.03'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T005-a6792ae836`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T006 recomputed 0.0326, which is within the printed bound '40'. [`R-02_Bratton_2015_Microscope_Focal_Shift-T006-6efa2d9306`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`]

### Failed

- None.

### Could not be run

- T101 (Mean of the tabulated Wiersma-theory focal-shift surface at the grid point nearest n2 = 1.33 and NA = 1.49, the 'Theory from [2]' entry of the method-comparison table.) ran, but its result could not be compared with the printed '0.73': execution missing_data: TableError: no usable values in column 'focal shift' for the population [`R-02_Bratton_2015_Microscope_Focal_Shift-T101-f4950d4237`, `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10`]
- T101 did not run (missing_data). [`R-02_Bratton_2015_Microscope_Focal_Shift-T101-f4950d4237`]

## Reporting gaps

### Documented problems

- The standard error of the S05 through-origin slope is 0.01256, which does not round to the printed ±0.02; the quoted uncertainty is therefore not reproduced as a standard error from that regression. [`R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7`]

### Missing information

- Claim 3 cannot be tested with the supplied files: α is obtained by fitting a stretched circle to active-contour coordinates; no available operator performs this geometric fit, so the value cannot be recomputed from the supplied outline data. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
- Claim 4 cannot be tested with the supplied files: α comes from an active-contour plus stretched-circle fit to the cell outline; no available operator reproduces this fit from the supplied coordinates. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5`]
- Claim 5 cannot be tested with the supplied files: Reproducing these deviations requires fitting a two-dimensional order-six polynomial to the S09 surface and recomputing the theory at two wavelengths; no available operator performs this fit. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p6`]
- Claim 7 could be checked only against printed or summary-level values; the observation-level data needed to reproduce it fully are not among the supplied files. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8`, `R-02_Bratton_2015_Microscope_Focal_Shift-T006-6efa2d9306`]
- Claim 8 could only be inspected, not recomputed from the supplied files. [`02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p9`]
- The S09 table does not provide usable focal-shift values for the theory population, so the Table 2 theory entry 0.73 could not be recomputed. [`R-02_Bratton_2015_Microscope_Focal_Shift-T101-f4950d4237`]
- A paired table of numerical aperture and measured focal shift is needed to test the direction claim against reported values; the supplied evidence contains only a computed correlation. [`R-02_Bratton_2015_Microscope_Focal_Shift-T007-64737e935e`]

## Questions for the authors

1. What quantity does the quoted ±0.02 uncertainty on α represent? The S05 through-origin slope has a standard error of 0.01256, which does not round to 0.02, and the figure caption describes dashed lines as 95% C.I.
2. Can you provide the analysis code or fitting procedure for the active-contour/stretched-circle fit used to obtain αringSphere = 0.59 and αcellMembrane = 0.52?
3. Can you provide the polynomial-fit code and the two-wavelength theory calculation used to obtain the RMSD values and the Table 2 polynomial entry?
4. Can you clarify the Table 2 theory entry 0.73? The supplied S09 table has no usable focal-shift values for the theory population, so it could not be recomputed.
5. For the bead-width claim, what are the individual bead-size groups and their measured distribution widths? The supplied check only tests a value against the 40 nm upper bound.
6. Can you provide the paired NA and focal-shift values underlying the statement that focal shift increases as NA decreases? A correlation was computed but not compared with printed values.

## Recommendation

**Major revision** (confidence: Medium)

The multiBead estimate and the n2/n1 comparison reproduce, but several central method-comparison values depend on unsupplied fitting code and data, and the uncertainty reporting is ambiguous. Major revision is warranted to supply the missing analysis and clarify the uncertainty.

## Sources

Where each id cited above points (receipts are the recorded runs of the tests).

| Id | Where | What it shows |
|---|---|---|
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p1` | paper.pdf, page 1 | "For distances 0-1.5 μm into an aqueous environment, our 1.49-NA objective has a relative focal shift of 0.57 ± 0.02, significantly smaller than the simple n2/n1 approximation of..." |
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p4` | paper.pdf, page 4 | "In our system, αmultiBead = 0.57" |
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p5` | paper.pdf, page 5 | "For our system using 1 μm spheres, αringSphere = 0.59 ±0.02." |
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p6` | paper.pdf, page 6 | "The root mean squared deviation between the surface and the data was about 0.001." |
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p10` | paper.pdf, page 10 | "All three methods presented here produce very similar estimates of about 0.57 for the apparent focal shift of a 1.49 NA objective imaging into water (Table 2)." |
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p8` | paper.pdf, page 8 | "These two surfaces (α486 and α646) are similar with an root mean squared difference of 0.0065 and a maximal absolute difference of 0.0110." |
| `02_Bratton_2015_Microscope_Focal_Shift:paper.pdf:p9` | paper.pdf, page 9 | "As the numerical aperture goes down, the focal shift goes up." |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T001-2983d65da8` | test T001 (linear_regression) on data/S05_dataset.csv | computed 0.5683; matches the printed 0.57 (and 2 more comparisons) |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T002-73d216d0e7` | test T002 (linear_regression) on data/S05_dataset.csv | computed 0.01256; matches the printed 0.02 (and 1 more comparison) |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T003-09cc40a614` | test T003 (formula) on paper.pdf, page 1 | computed 0.8808 (88.08%); matches the printed 0.88 (and 1 more comparison) |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T004-efca88ee90` | test T004 (lookup_value) on data/S11_dataset.csv | computed 0.5969; matches the printed 0.6 |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T005-a6792ae836` | test T005 (lookup_value) on data/S11_dataset.csv | computed 0.0289; matches the printed 0.03 |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T006-6efa2d9306` | test T006 (lookup_value) on data/S06_dataset.csv, cell B3 | computed 0.0326; was not compared with the printed 20 (and 1 more comparison) |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T007-64737e935e` | test T007 (correlation) on data/S11_dataset.csv | computed -0.8224 |
| `R-02_Bratton_2015_Microscope_Focal_Shift-T101-f4950d4237` | test T101 (grouped_aggregate) on data/S09_dataset.csv | did not run: TableError: no usable values in column 'focal shift' for the population |
