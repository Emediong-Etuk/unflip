# Unflip

**Adaptive Data rewrote your answers. Unflip finds the ones it changed.**

**[Open the live site](https://unflip.onrender.com)** · [one-minute pitch](https://unflip.onrender.com/videos/pitch.mp4) · [how it works, 2:40](https://unflip.onrender.com/videos/walkthrough.mp4)

![Unflip showing a real Adaptive Data run](docs/img/result.png)

Adaptive Data improves a training set by writing a new answer for every row. Sometimes the new answer no longer says what yours said.
Unflip compares every new answer with your original, repairs what changed or puts your original back, and gives you a clean file that anyone can check again.

## Judges, start here

No account, key or money needed.

1. Open the [live site](https://unflip.onrender.com) and press **See a real result**. It is a real run, not a mock-up.
2. Open one changed row. Your answer and the new one are side by side. **What the agents did** lists every model, call and retry.
3. Press **Everything, with verify.py**, unzip it, and run `python verify.py original.jsonl adapted.jsonl clean.jsonl report.json`.
   It works offline and prints PASS. Edit one digit in `clean.jsonl` and it fails.

## What we found

| Our real Adaptive Data runs, 300 rows each | Changed | What happened |
|---|---|---|
| [A: rows we made up](evidence/run_a/drift.json) | **106** | All 100 store answers lost their link, and 6 correct invoice verdicts became INCORRECT. No ticket label changed. Adaption's quality score went **up**, from 7.0 to 8.1 |
| [B: the same rows, told not to change them](evidence/run_b/drift.json) | **104** | The links were lost again, and 4 verdicts flipped |
| [C: public rows other people wrote](evidence/run_c/unflip.json) | **154** | 20 of 100 bank labels changed. All 100 maths answers lost the last line, such as `#### 76`, that marks the final answer. The number itself changed in 2 |

This is one run of each, and drift varies a lot: other public runs lost very little. Changed does not mean wrong, and some new answers are better.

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

**An agent can never mark its own work as passed.** Agents suggest. Code checks. Two judges read what code cannot settle, and an
investigator picks its own tools to prove them wrong. It can send a row to be repaired, and it can never approve one the judges did not. While a row waits for you, the clean file holds your original answer.

| You asked for | Where to see it |
|---|---|
| Several agents working together | [contract](backend/app/contract/__init__.py), [judges](backend/app/judges/__init__.py), [repair](backend/app/repair/__init__.py), run by the [orchestrator](backend/app/orchestrator/worker.py) |
| An agent that chooses its own steps and tools | [investigator](backend/app/investigator/__init__.py), and [why it can only be stricter](docs/ARCHITECTURE.md#the-agent-that-chooses-its-own-steps) |
| Structured outputs, rate limits, spare models | [chat.py](backend/app/adaption_client/chat.py) |
| Crashes and failures | [Why a restart loses nothing](docs/ARCHITECTURE.md#why-a-restart-loses-nothing), [table of failures](docs/ARCHITECTURE.md#when-something-fails), [tests that crash every step](backend/tests/test_pipeline.py) |
| Real runs from start to finish | [Dataset and run IDs](docs/PROOF.md) |

**Why Adaption:** Unflip reads its exports, starts Adaptive Data runs, uses its hosted models for every agent, and can send the clean file back, ready for training.
Its quality score is an average. Unflip gives a result for every row, compared with your answer.

## Does it work?

We planted 300 changes in 600 made-up rows and saved each test before its first score.

| Blind test | Missed | Honest rows wrongly flagged | Rows left for a person |
|---|---|---|---|
| [1, code only](evidence/heldout_code_only.json) | 22 of 300 | 0 | 70 |
| [2, with two judges](evidence/heldout2_agents.json) | 8 of 300 | 0 | 20 |
| [3, code only, first score](evidence/heldout3_code_only.json) | 3 of 300 | **70 of 300**, fixed since | 116 |
| [3, all agents](evidence/heldout3_agents.json) | **3 of 300** | 1 | 0 |

In test 3 the judges alone would have missed 18. In [a fourth test](evidence/long_answers_blind.json), on long real answers, the investigator alone caught 35 of the 36 planted changes that reached it, and flagged 0 of 26 answers without one.
Every result, also the poor ones: [test report](docs/TEST_REPORT.md).

## What it cannot do

- It shows that an answer was **preserved**, not that it was **true**.
- Meaning in free text depends on AI models, and they can all be wrong. We still miss some changes.
- Our blind tests use made-up rows. Nobody outside the project has used it on their own data yet, as far as we know.
- It needs your original answers, and it does not handle preference pairs or images.

## Run it yourself

```bash
docker compose up
```

Open http://localhost:8000. Without a key it checks with code only. Set `ADAPTION_API_KEY` first to switch the agents on.

Tests, with Python 3.12 (271 tests, about half a minute):

```bash
pip install -r backend/requirements-dev.txt && python -m pytest backend/tests
```

More: [architecture](docs/ARCHITECTURE.md) · [decisions](docs/DECISIONS.md) · [test report](docs/TEST_REPORT.md) · [proof](docs/PROOF.md) · [credits](docs/CREDITS.md)

Built in December 2026 with Claude Code. Independent, not made by Adaption. [MIT licence](LICENSE).
