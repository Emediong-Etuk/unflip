# Unflip

**Adaptive Data rewrote your answers. Unflip finds the ones it changed.**

**Live: https://unflip.onrender.com** (free hosting: if it is asleep, the first visit can take about a minute)

**Watch: [the one-minute pitch](https://unflip.onrender.com/videos/pitch.mp4) · [how it works, in two and a half minutes](https://unflip.onrender.com/videos/walkthrough.mp4)**

![Unflip showing a real Adaptive Data run](docs/img/result.png)

Adaptive Data improves a training set by writing a new answer for every row. Sometimes the new answer no longer says what yours said.
We ran 300 rows through it with default settings, and **106 answers changed**:

| Kind of answer | Changed | What happened |
|---|---|---|
| Support ticket labels | **0 of 100** | Every label came back exactly right |
| Invoice checks | **6 of 100** | A correct verdict became INCORRECT, with a wrong total |
| Store policy answers | **100 of 100** | The link was gone, and many said the policy was not known |

Adaption's own quality score went **up** on that run, from 7.0 to 8.1. A better style score cannot show that an answer flipped.
[Counts](evidence/run_a/drift.json) · [raw export](evidence/run_a/export.jsonl) · [score](evidence/run_a/evaluation.json)

**Telling it not to change them did not fix it.** We ran the same 300 rows again with written rules: never change a label, verdict,
number or link. **104 answers changed.** Labels were again perfect and wrong invoice verdicts fell to 4, but every policy link was lost
again, and 84 of the 100 policy answers came back as the question, reworded. This time Adaption's score went down, from 7.0 to 6.4.
[Counts](evidence/run_b/drift.json) · [raw export](evidence/run_b/export.jsonl) · [score](evidence/run_b/evaluation.json)

**On real public data it happens too.** Those rows are made up, so we also ran 300 rows that other people wrote, with default settings:

| Public dataset | Changed |
|---|---|
| Banking77, one label per customer message | **20 of 100** got another label. In 6 of them the new label is not in the list of allowed labels at all |
| GSM8K, school maths | **100 of 100** lost the last line, such as `#### 76`, that marks the final answer. The number itself changed in 2, and both questions can be read in two ways |
| Dolly 15k, reading questions | **12 of the 51** answers with numbers lost at least one. Some of the new answers are better than the old ones |

We had not planned to count the lost line. The contract agent noticed it, and Unflip put it back in 93 answers. In the other 7 the original answer went back.
[What Unflip did](evidence/run_c/unflip.json) · [counts](evidence/run_c/drift.json) · [raw export](evidence/run_c/export.jsonl) · [how the rows were drawn](bench/real_data.py)

This is one run of each. Your data may do better or worse.

Unflip compares every new answer with your original, repairs what changed, and gives you a clean file that anyone can check again.

## Judges, start here

No account, key or money needed.

1. Open the [live site](https://unflip.onrender.com) and press **See a real result**. It is the run above, not a mock-up.
2. Open one changed row. Your answer and the new one are side by side. **What the agents did** lists every model, call and retry.
3. Press **Everything, with verify.py**, unzip it, and run `python verify.py original.jsonl adapted.jsonl clean.jsonl report.json`.
   It works offline and prints PASS. Edit one digit in `clean.jsonl` and it fails.

You can also drop in your own Adaption export, or start a real 20-row run while the shared credits last.

| You asked for | Where to see it |
|---|---|
| Several agents working together | [contract](backend/app/contract/__init__.py), [two judges](backend/app/judges/__init__.py), [repair](backend/app/repair/__init__.py), run by the [orchestrator](backend/app/orchestrator/worker.py) |
| An agent that chooses its own steps and tools | The [investigator](backend/app/investigator/__init__.py) and [why it can only be stricter](docs/ARCHITECTURE.md#the-agent-that-chooses-its-own-steps) |
| Structured outputs, rate limits, spare models | [chat.py](backend/app/adaption_client/chat.py) |
| State that survives a crash | [How it works](docs/ARCHITECTURE.md#why-a-restart-loses-nothing), [tests that crash every step](backend/tests/test_pipeline.py), and the walkthrough at about 1:33 |
| What happens when something fails | [Table of failures](docs/ARCHITECTURE.md#when-something-fails) |
| Measured reliability | [Results](#results), with what we missed, and the [test report](docs/TEST_REPORT.md) |
| A real run from start to finish | [Dataset and run IDs](#proof) |

## How it works

```mermaid
flowchart LR
  A[Adaption export] --> B[Agent suggests<br/>what must not change] --> C((You confirm))
  C --> D[Code checks<br/>every row]
  D -- unclear --> E[Two different<br/>AI judges]
  D -- changed --> F[Repair agent]
  F --> G[Code and both<br/>judges again]
  E -- both say same --> V[Investigator picks its<br/>own tools to prove them wrong]
  E -- disagree --> V
  V -- finds a change --> F
  V -- cannot tell --> H((You decide))
  G -- fails --> I[Original goes back]
```

**An agent can never mark its own work as passed.** Agents suggest. Code checks. Judges only see what code cannot settle. One vote can never keep a row.
When both judges would keep a row, or disagree, an investigator chooses its own tools and tries to prove them wrong. When it finds a change, it sends the row to be repaired. It can never approve one. While a row waits for you, the clean file holds your original answer.

More: [architecture](docs/ARCHITECTURE.md) · [decisions](docs/DECISIONS.md) · [test report](docs/TEST_REPORT.md)

## Why this needs Adaptive Data

Unflip reads Adaption's exports, starts Adaptive Data runs, uses Adaption's hosted models for every agent, and can send the clean
file back as a raw dataset, ready for training. Adaption's Custom Evals are useful, and they answer another question: they give an
average score over a sample. Unflip gives a result for every row, compared with the answer you started with.

## Results

| What we measured | Result | File |
|---|---|---|
| Answers changed, default settings | 106 of 300 | [run A](evidence/run_a/drift.json) |
| Answers changed, with rules against it | 104 of 300 | [run B](evidence/run_b/drift.json) |
| Planted changes missed, first blind test, code only | 22 of 300 | [set 1](evidence/heldout_code_only.json) |
| Second blind test, after fixing what the first one showed, code only | 2 of 300 missed, 59 of 300 untouched rows left for a person | [set 2](evidence/heldout2_code_only.json) |
| The same second test with the AI judges, before we had the investigator | 8 of 300 missed, 0 of 300 untouched rows left for a person | [set 2, judges](evidence/heldout2_agents.json) |
| Third blind test, code only, first score | 3 of 300 missed, but **70 of 300 honest rewrites wrongly flagged** | [set 3](evidence/heldout3_code_only.json) |
| The same test after fixing the cause, so no longer unseen for the code | 3 of 300 missed, 0 wrongly flagged | [set 3, after](evidence/heldout3_code_only_after_fix.json) |
| **The same third test with all the agents** | **297 of 300 caught (99%), 3 missed**, 1 honest rewrite wrongly flagged, nothing left for a person. The judges alone would have missed 18 | [set 3, agents](evidence/heldout3_agents.json) |
| Honest rewrites wrongly flagged, sets 1 and 2 | 0 of 300 each time | same files |
| What Unflip did with run A | 194 kept, 13 repaired, 93 original answers put back | [result](evidence/demo_run.json) |
| One 5,000-row file on the public site, from upload to result | 31.5 seconds | [speed](evidence/speed_production.json) |
| 20 people checking 5,000 rows each, on our test machine | 20 of 20 finished | [load test](evidence/load_local.json) |

Others saw it too. In [Padmini Matam's audit](https://github.com/Padmini-Matam/numeric-fact-checker/blob/main/reports/adaptive_data_audit.md)
of 5,000 rows, 1,308 verdicts changed although the instructions said not to change them. That is their own measurement. Drift varies a lot:
other public runs lost very little.

## Run it yourself

```bash
docker compose up
```

Open http://localhost:8000. Without a key it checks with code only. Set `ADAPTION_API_KEY` first to switch the agents on.

## Proof

| | |
|---|---|
| Public site, tested after deployment, with the commit it ran | [12 of 12 checks](evidence/smoke_production.json) |
| Run A dataset | `dff72c2c-111b-40c0-9bb9-3b3d14a44007` |
| Run A run | `dataset-dff72c2c-111b-40c0-9bb9-3b3d14a44007-1798560544417` |
| Run B dataset | `72437941-6960-4375-8bce-c60048294638` |
| Run C dataset, the public rows | `82edbe4c-20e3-491d-a81d-b6b0310aae1e` |
| Run C run | `dataset-82edbe4c-20e3-491d-a81d-b6b0310aae1e-1798574635952` |
| Run B run | `dataset-72437941-6960-4375-8bce-c60048294638-1798563614071` |
| Times, settings and SHA-256 of input and export | [meta.json](evidence/run_a/meta.json) · [run B](evidence/run_b/meta.json) |
| A 20-row live run started on the public site | [dataset, run, result](evidence/live_production.json) |
| The live run in the walkthrough video | [dataset, run, result](evidence/live_video.json) |

## What it cannot do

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

## Credits

Adaption (Adaptive Data, hosted models, Python SDK), FastAPI, SQLAlchemy, Polars, RE2, Pydantic, Postgres on Neon, React, Vite, Tailwind CSS,
Motion, driver.js, Playwright, axe-core, Hypothesis and pytest. The voice in the videos is generated with [ElevenLabs](https://elevenlabs.io). The audit is by Padmini Matam. We link to that audit and copy none of its data.
Run C uses rows from [GSM8K](https://huggingface.co/datasets/openai/gsm8k) (MIT), [Banking77](https://huggingface.co/datasets/PolyAI/banking77) (CC BY 4.0) and
[Dolly 15k](https://huggingface.co/datasets/databricks/databricks-dolly-15k) (CC BY-SA 3.0), with small edits listed in [the script](bench/real_data.py). Those rows keep their own licences.

Built between 1 and 31 December 2026 with Claude Code.

## Licence

[MIT](LICENSE)
