# Unflip

**Adaptive Data rewrote your answers. Unflip finds the ones it changed.**

**Live: https://unflip.onrender.com** (free hosting: after a quiet spell, the first visit can take about a minute)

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

This is one run of each on data we made up. Your data may do better or worse.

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
  E -- disagree --> H((You decide))
  G -- fails --> I[Original goes back]
```

**An agent can never mark its own work as passed.** Agents suggest. Code checks. Judges only see what code cannot settle. One vote never decides,
but two judges who are both wrong can let a change through. That is most of what we [missed](#results). While a row waits for you, the clean file holds your original answer.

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
| The same second test with the AI judges | 8 of 300 missed, 0 of 300 untouched rows left for a person | [set 2, judges](evidence/heldout2_agents.json) |
| Honest rewrites wrongly flagged | 0 of 300 every time | same files |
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
- Our test rows are made up by a script. The store questions ask about an invented shop, so the model could not know the policy without
  reading the answer it was given. Your data may drift more or less.
- The public examples from other people are not a fair sample.

## Credits

Adaption (Adaptive Data, hosted models, Python SDK), FastAPI, SQLAlchemy, Polars, RE2, Pydantic, Postgres on Neon, React, Vite, Tailwind CSS,
Motion, driver.js, Playwright, axe-core, Hypothesis and pytest. The voice in the videos is generated with [ElevenLabs](https://elevenlabs.io). The audit is by Padmini Matam. We link to other people's work and copy none of their data.
Built between 1 and 31 December 2026 with Claude Code.

## Licence

[MIT](LICENSE)
