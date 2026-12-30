# Proof

| | |
|---|---|
| Public site, tested after deployment, with the commit it ran | [12 of 12 checks](../evidence/smoke_production.json) |
| Run A dataset | `dff72c2c-111b-40c0-9bb9-3b3d14a44007` |
| Run A run | `dataset-dff72c2c-111b-40c0-9bb9-3b3d14a44007-1798560544417` |
| Run B dataset | `72437941-6960-4375-8bce-c60048294638` |
| Run C dataset, the public rows | `82edbe4c-20e3-491d-a81d-b6b0310aae1e` |
| Run C run | `dataset-82edbe4c-20e3-491d-a81d-b6b0310aae1e-1798574635952` |
| Run B run | `dataset-72437941-6960-4375-8bce-c60048294638-1798563614071` |
| Times, settings and SHA-256 of input and export | [meta.json](../evidence/run_a/meta.json) · [run B](../evidence/run_b/meta.json) |
| A 20-row live run started on the public site | [dataset, run, result](../evidence/live_production.json) |
| The live run in the walkthrough video | [dataset, run, result](../evidence/live_video.json) |

## The three runs in detail

We ran 300 rows through it with default settings, and **106 answers changed**:

| Kind of answer | Changed | What happened |
|---|---|---|
| Support ticket labels | **0 of 100** | Every label came back exactly right |
| Invoice checks | **6 of 100** | A correct verdict became INCORRECT, with a wrong total |
| Store policy answers | **100 of 100** | The link was gone, and many said the policy was not known |

Adaption's own quality score went **up** on that run, from 7.0 to 8.1. A better style score cannot show that an answer flipped.
[Counts](../evidence/run_a/drift.json) · [raw export](../evidence/run_a/export.jsonl) · [score](../evidence/run_a/evaluation.json)

**Telling it not to change them did not fix it.** We ran the same 300 rows again with written rules: never change a label, verdict,
number or link. **104 answers changed.** Labels were again perfect and wrong invoice verdicts fell to 4, but every policy link was lost
again, and 84 of the 100 policy answers came back as the question, reworded. This time Adaption's score went down, from 7.0 to 6.4.
[Counts](../evidence/run_b/drift.json) · [raw export](../evidence/run_b/export.jsonl) · [score](../evidence/run_b/evaluation.json)

**On real public data it happens too.** Those rows are made up, so we also ran 300 rows that other people wrote, with default settings:

| Public dataset | Changed |
|---|---|
| Banking77, one label per customer message | **20 of 100** got another label. In 6 of them the new label is not in the list of allowed labels at all |
| GSM8K, school maths | **100 of 100** lost the last line, such as `#### 76`, that marks the final answer. The number itself changed in 2, and both questions can be read in two ways |
| Dolly 15k, reading questions | **12 of the 51** answers with numbers lost at least one. Some of the new answers are better than the old ones |

We had not planned to count the lost line. The contract agent noticed it, and Unflip put it back in 94 answers. In the other 6 the original answer went back. This is our third try, after fixing two faults. [All three](TEST_REPORT.md#the-same-rows-through-all-of-unflip).
[What Unflip did](../evidence/run_c/unflip.json) · [counts](../evidence/run_c/drift.json) · [raw export](../evidence/run_c/export.jsonl) · [how the rows were drawn](../bench/real_data.py)

This is one run of each. Your data may do better or worse.

## Results

| What we measured | Result | File |
|---|---|---|
| Answers changed, default settings | 106 of 300 | [run A](../evidence/run_a/drift.json) |
| Answers changed, with rules against it | 104 of 300 | [run B](../evidence/run_b/drift.json) |
| Planted changes missed, first blind test, code only | 22 of 300 | [set 1](../evidence/heldout_code_only.json) |
| Second blind test, after fixing what the first one showed, code only | 2 of 300 missed, 59 of 300 untouched rows left for a person | [set 2](../evidence/heldout2_code_only.json) |
| The same second test with the AI judges, before we had the investigator | 8 of 300 missed, 0 of 300 untouched rows left for a person | [set 2, judges](../evidence/heldout2_agents.json) |
| Third blind test, code only, first score | 3 of 300 missed, but **70 of 300 honest rewrites wrongly flagged** | [set 3](../evidence/heldout3_code_only.json) |
| The same test after fixing the cause, so no longer unseen for the code | 3 of 300 missed, 0 wrongly flagged | [set 3, after](../evidence/heldout3_code_only_after_fix.json) |
| **The same third test with all the agents** | **297 of 300 caught (99%), 3 missed**, 1 honest rewrite wrongly flagged, nothing left for a person. The judges alone would have missed 18 | [set 3, agents](../evidence/heldout3_agents.json) |
| Honest rewrites wrongly flagged, sets 1 and 2 | 0 of 300 each time | same files |
| What Unflip did with run A | 194 kept, 13 repaired, 93 original answers put back | [result](../evidence/demo_run.json) |
| One 5,000-row file on the public site, from upload to result | 31.5 seconds | [speed](../evidence/speed_production.json) |
| 20 people checking 5,000 rows each, on our test machine | 20 of 20 finished | [load test](../evidence/load_local.json) |

Others saw it too. In [Padmini Matam's audit](https://github.com/Padmini-Matam/numeric-fact-checker/blob/main/reports/adaptive_data_audit.md)
of 5,000 rows, 1,308 verdicts changed although the instructions said not to change them. That is their own measurement. Drift varies a lot:
other public runs lost very little.

## All known limits

- It shows that an answer was **preserved**, not that it was **true**. If your original was wrong, Unflip keeps it wrong.
- "Changed" does not mean "wrong". Sometimes the new answer is better, so you can accept it.
- Meaning in free text depends on two AI models. Both can be wrong. In our own result, row 189 has the right
  facts back, but one sentence still says the store is not known, and both judges let it through.
- An export without your original answers needs the original file too.
- It does not handle preference pairs or images.
- With no one to say what matters, it protects every number. In worked maths it then flags rows where only the working changed.
- The rows of runs A and B and the blind tests are made up by a script. The store questions ask about an invented shop, so the model could not know the policy without
  reading the answer it was given. Your data may drift more or less.
- The public examples from other people are not a fair sample.

