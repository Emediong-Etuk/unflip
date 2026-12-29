# How Unflip is built

One rule shapes everything: **an agent can never mark its own work as passed.** Code decides every row it can. A
row that code cannot settle is kept only when two different models both say the answer is the same, and an investigator then fails to
prove them wrong. Otherwise it is repaired or goes to a person. A repair needs the code check and both judges. Models can still be wrong
together, and the [blind tests](TEST_REPORT.md#blind-tests) show how often that happened.

```mermaid
flowchart LR
  F[Export file] --> I[intake<br/>find columns, match originals]
  L[Live run on Adaption] --> I
  I --> C[contract agent<br/>what must not change]
  C --> P1((person confirms))
  P1 --> K[checker<br/>code, every row]
  K -- same --> KEPT
  K -- unclear --> J[judge A + judge B<br/>different models]
  J -- both: same --> V[investigator<br/>picks its own tools]
  V -- agrees --> KEPT
  J -- disagree or unsure --> V
  V -- finds a change --> R
  V -- cannot tell --> N[needs you]
  J -- both: different --> R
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
| `backend/app/investigator` | One agent tries to prove the judges wrong. It picks its own tools and their order, up to five. See below. |
| `backend/app/repair` | One agent rewrites an adapted answer so the original facts are back. Its output goes to the checker and then to both judges, not to the file. If the new answer kept none of the facts and is over three times as long, there is nothing worth repairing, so the original goes back at once. |
| `backend/app/orchestrator` | The state machine, the leases and the workers. |
| `backend/app/adaption_client` | The only code that talks to Adaption: hosted chat models, uploads, runs, exports, evaluations. |
| `backend/app/api` | Clean file, report and downloads. |
| `verify` | Builds `verify.py`, one file that rechecks a clean file offline. |
| `frontend` | React site. FastAPI serves the built files, so there is one service to run. |

## The agent that chooses its own steps

Two judges can be wrong together: both read "17 goats" and saw "17 cars". The investigator gets the rows that both judges want to
keep, and the rows they disagree about. It has five tools, all plain code: compare the numbers and what they count, list every "not" and "never", list the words that differ,
compare the links, and search both texts. After each result it decides what to look at next, or gives its verdict. The page shows every
step it chose and why.

It decides how to look and what happens next, in one direction only. When it finds a change, it hands the row to the repair agent. When only a
side detail was left out or added, it says so and the judges' decision stands: two judges who agree keep the row, and a split vote goes to a person. When it
cannot tell, the row goes to a person. It cannot keep a row that the judges did not keep, write an answer, or see another row. If it is
wrong about a change, the worst result is that your original answer goes back in the file. If it gives no verdict in time, the row goes to a person. It uses a
different model from both judges. When no such model is available, the judges' decision stands, and the agent table shows that it did not run.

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
| The repair, contract or investigator model hangs | Stopped after 40 seconds. A spare model takes over, never one that also judges. |
| The free server would fall asleep | Until a set date it opens its own address every 10 minutes. |

A row that still needs a person carries its **original** answer in the clean file, so an undecided change never reaches training.

## Safety

- Dataset text is data. It is sent to agents as quoted JSON, and a reply must fit a fixed schema. Only the investigator
  has tools, and they can only read the two texts of its own row. An
  instruction hidden in a row cannot change a row that code has settled, and a judge's quote must really be in the text. It could still
  get a row that code was unsure about kept, if it fooled both judges. The report marks every row the judges decided.
- The Adaption key is read from the environment. A visitor's own key is held in memory for that run only.
- A run opens only through its link, which holds 128 random bits. Anyone you give the link to can open it, and the page says so. Files are deleted after 24 hours, or at once on request.
- Patterns run on RE2, which cannot be made to hang by a crafted pattern.
- Uploads are limited in size, rows and unpacked size. CSV downloads cannot start a spreadsheet formula.
- Logs hold run IDs and counts, never rows. A test checks this.
