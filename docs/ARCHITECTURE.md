# How Unflip is built

One rule shapes everything: **an agent can never mark its own work as passed.** Code decides every row it can. A
row that code cannot settle is kept only when two different models both say the answer is the same. Otherwise it is repaired or goes to
a person. A repair needs the code check and both judges. So two judges who are both wrong can let a changed row through, and that
happened with 8 of 300 planted changes in our [second blind test](TEST_REPORT.md#blind-tests).

```mermaid
flowchart LR
  F[Export file] --> I[intake<br/>find columns, match originals]
  L[Live run on Adaption] --> I
  I --> C[contract agent<br/>what must not change]
  C --> P1((person confirms))
  P1 --> K[checker<br/>code, every row]
  K -- same --> KEPT
  K -- unclear --> J[judge A + judge B<br/>different models]
  J -- both: same --> KEPT
  J -- both: different --> R
  J -- disagree or unsure --> N[needs you]
  K -- changed or lost --> R[repair agent]
  R --> K2[checker, then<br/>both judges again]
  K2 -- passes --> REPAIRED
  K2 -- fails twice --> O[original answer restored]
  N --> P2((person))
```

## The parts

| Folder | Job |
|---|---|
| `backend/app/intake` | Reads JSONL, JSON, CSV and Parquet within size limits. Works out which column holds which answer, and asks when it is not sure. |
| `backend/app/contract` | An agent sees a sample and proposes what must survive: labels, numbers, links, yes or no. It is only used after a person confirms it. Built-in rules replace it when no model answers. |
| `backend/app/checker` | Standard-library Python. Decides kept, changed, lost or unclear for each row. The same source is copied into `verify.py`. |
| `backend/app/judges` | Two different hosted models look at rows the code cannot settle. Neither sees the other's vote. |
| `backend/app/repair` | One agent rewrites an adapted answer so the original facts are back. Its output goes to the checker and then to both judges, not to the file. If the new answer kept none of the facts and is over three times as long, there is nothing worth repairing, so the original goes back at once. |
| `backend/app/orchestrator` | The state machine, the leases and the workers. |
| `backend/app/adaption_client` | The only code that talks to Adaption: hosted chat models, uploads, runs, exports, evaluations. |
| `backend/app/api` | Clean file, report and downloads. |
| `verify` | Builds `verify.py`, one file that rechecks a clean file offline. |
| `frontend` | React site. FastAPI serves the built files, so there is one service to run. |

## Why a restart loses nothing

Runs and rows live in Postgres. A worker claims a run with `SELECT … FOR UPDATE SKIP LOCKED` and holds a short lease, which a
heartbeat renews. Work is done in batches of 250 rows, and each batch is saved before the next begins. If the process dies, the
lease expires and any worker continues from the last saved batch. Judge votes are remembered by content, so the same question is
not paid for twice. Some workers only take work that needs no model, or new files, so a visitor never waits behind other runs that
wait for a slow model. A live run sends an idempotency key, so a retry cannot start a second paid run.

## When something fails

| What fails | What happens |
|---|---|
| A model times out or is rate limited | Retried with backoff. Then the run pauses and tries later. |
| No model is available | Built-in rules replace the contract agent. Unclear rows go to a person. |
| A model returns unusable text twice | Counted as no opinion. The row goes to a person. |
| Repair fails the check twice | The original answer goes in the clean file. |
| Server stops | Another worker resumes the run. |
| A live run is over budget | Refused before any credits are spent. There is a daily limit and a lifetime limit on our key. |
| Adaption's hourly launch limit is reached | The page says how long to wait. A visitor can use their own key or open the finished result. |
| The repair or contract model hangs | Stopped after 40 seconds. A spare model takes over, never one that also judges. |

A row that still needs a person carries its **original** answer in the clean file, so an undecided change never reaches training.

## Safety

- Dataset text is data. It is sent to agents as quoted JSON, agents have no tools, and a reply must fit a fixed schema. An
  instruction hidden in a row cannot change a row that code has settled, and a judge's quote must really be in the text. It could still
  get a row that code was unsure about kept, if it fooled both judges. The report marks every row the judges decided.
- The Adaption key is read from the environment. A visitor's own key is held in memory for that run only.
- A run opens only through its link, which holds 128 random bits. Anyone you give the link to can open it, and the page says so. Files are deleted after 24 hours, or at once on request.
- Patterns run on RE2, which cannot be made to hang by a crafted pattern.
- Uploads are limited in size, rows and unpacked size. CSV downloads cannot start a spreadsheet formula.
- Logs hold run IDs and counts, never rows. A test checks this.
