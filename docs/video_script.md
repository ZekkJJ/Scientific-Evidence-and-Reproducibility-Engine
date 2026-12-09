# Video script: Scientific Compiler (3:24)

The demo video as rendered: eight scenes, 1920×1080, about 537 words of voice-over (ElevenLabs, `eleven_multilingual_v2`, about 160 words a minute). It has no music or sound effects. Subtitles are burned in, built from the voice-over's word timings, and the same lines also come as a synced `.srt` caption file. It is built in Remotion from the run folders. Every number on screen and in the narration is read from a run's own files, not typed in.

Sources:

- **Main run, scenes 4, 6, 7 and 8:** the five starter papers with `gpt-6.2-sol`, run on 2026-12-09 with code snapshot 4 (341 s, $1.36; 10 Verified, 0 Contradicted, 27 Cannot be assessed).
- **Scene 2 terminal:** the `claude-sonnet-5-5` run on the same papers (71.48 s, $1.21).
- **Budget figure, scene 7:** the `gpt-6-luna` run.
- **Scene 5:** the documented earlier run (`docs/documented_failure.md`, Trace 1), labelled as such.

Paths on screen are shown as `C:\demo\...`. Only single sentences, rows or cells of a paper are shown, never a whole page or table.

## Scene 1: title (0:00–0:17)

**On screen.** "Scientific Compiler", with the subtitle "Traceable review and reproduction of scientific papers".

**Narration.** "Scientists who review new papers rarely have time to redo the math themselves. Scientific Compiler does. It takes a study's own data, recalculates the numbers from scratch, and links every finding to an exact page, cell, or line."

## Scene 2: one command (0:17–0:32)

**On screen.** A terminal: `uv run review --input .\papers --output .\out_sonnet`, then the run's real summary line (`5 dossiers (5 full, 0 deterministic, 0 minimal) in 71.48 s; … cost $1.2121; missing outputs 0`), then `dir -Name .\out_sonnet`. The dossiers folder, collection summary and run report are highlighted as they are named. Below the terminal: OpenAI, Anthropic, Google.

**Narration.** "One command reviews one study folder or a whole batch of papers. One key from OpenAI, Anthropic, or Google is enough. It writes a report for each paper, an overview of the batch, and a run summary with time and cost."

## Scene 3: how it works (0:32–1:02)

**On screen.** The pipeline: methodology compiler, a wall marked "blind to printed answer", blind executor (19 built-in tools), trusted comparator, blind re-check, citation linker. Each stage lights up as it is named, followed by the three comparator rules.

**Narration.** "First, an AI reads the paper and writes a test for each claim: which table, which rows, which formula." *(pause)* "It never gets to run that test. Nineteen built-in tools compute the result blind, never seeing the printed answer. One strict checker compares the two. A number that does not round to the printed one is flagged, a cutoff can never flip, and a count cannot be off by one. Then the AI writes the review, limited to what the checks allow."

## Scene 4: one claim, its verdict, its sources (1:02–1:37)

**On screen.**

1. Strittmatter et al. (1993), claim 4, as printed (one sentence, `paper.pdf`, page 3).
2. Its evidence check, Cannot be assessed. Six checks match. T009 (close, does not round) is dimmed. T007 (5.068 against the printed 2.44) is focused, with arrows to its receipt ID and its page.
3. The work receipt: input anchors, formula and inputs, code hash.
4. The method sentence (page 2): "we applied the Z statistic as outlined by Schellenberg et al. (17)", and the dossier's problem line.

**Narration.** "Here is a claim about an Alzheimer's risk gene. The paper prints how often the risk version appears, its margin of error, and a final score of 2.44. The first numbers match. The final score does not: the same numbers give 5.07 under the usual formula. Every line links to its proof: the exact page, and a saved work receipt with where each number was read, the formula, and a fingerprint of the code. But the paper never gave its formula. It only pointed to an older study. So the review reports the gap instead of calling the paper wrong."

## Scene 5: checking the check (1:37–2:06)

**On screen.** A small label: "Earlier run · 2026-12-07 · development model deepseek-v4.1-flash". Parsons et al. 2008, claim 8: 11 / 11 = 100% (our check: altered samples only), then 11 / 22 = 50% (all samples screened). Beside it is the blind re-check, with `printed_value: [masked]` and its defect, labelled as paraphrased in the documented write-up.

**Narration.** "Many mismatches are errors in our own check, not in the paper. In an earlier run, a check divided eleven altered tumor samples by themselves: one hundred percent instead of fifty, because that table listed only the altered samples. So every failed check goes to a second AI reviewer, with the printed answer hidden, judging from the method and the data alone. It caught the mistake, withdrew the comparison, and its corrected check matched the paper."

## Scene 6: the source filter (2:06–2:38)

**On screen.** The `firewall` block of `run_report.json`, with one stripped reason, plus four figures: 316 statements checked, 40 failed a check, 24 cut, 16 replaced with plain text from the sources.

**Narration.** "Every sentence in a report must clear a source filter. Automatic checks confirm each cited page or cell exists, quotes are real, and every number matches a source or a receipt. Then one AI pass checks that the evidence supports the sentence. In one five-paper run, 316 statements were checked and 40 failed. Twenty-four were cut, and sixteen were replaced with plain text from the sources. One fake source breaks trust, so we would rather say less."

## Scene 7: time and cost (2:38–3:03)

**On screen.** The `per_paper` block of `run_report.json`: the model, the wall time and the cost per paper. The JSON then fades out, and four cards sit at the centre, each lit as it is named:

- `gpt-6.2-sol` (recommended): $0.27 a paper, 5 papers in 341 s
- `claude-sonnet-5-5`: $0.24 a paper, all 5 in 71 s
- `gpt-6-luna` (budget): about $0.01 a paper, on earlier code
- security: 0 scripts run, API-only traffic

**Narration.** "With OpenAI's recommended model, five papers side by side took just under six minutes, at about twenty-seven cents a paper. Anthropic's model ran all five in 71 seconds, at about twenty-four cents a paper. OpenAI's budget model runs about one cent a paper. No code from a paper ever runs on your machine, and nothing leaves it except the model call."

## Scene 8: close (3:03–3:24)

**On screen.** The verdict table, each row appearing as it is spoken:

| Verdict | Rule | Count |
|---|---|---|
| Verified | recomputed numbers match the paper | 10 |
| Contradicted | a stated number fails its check | 0 |
| Cannot be assessed | supplied files cannot settle it | 27 |

Then the closing card: "The AI that designs a check never gets to declare it passed." and the repository link. The card stays up 2.2 s after the last word.

**Narration.** "Across five papers, it verifies the 10 claims the data supports, and lists what is missing for the other 27, instead of guessing. Recalculated numbers, exact sources, and grounded verdicts." *(pause)* "The AI that designs a check never gets to declare it passed."
