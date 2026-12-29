# Test report

All runs are from 29 December 2026 unless a line says otherwise. Failures are listed with what fixed them.

## What passes now

| Check | Result |
|---|---|
| Backend tests: checker, file reading, agents, crash recovery, API | 239 passed on SQLite, and again on Postgres 16 |
| Pipeline and API tests on Postgres 16, through a pooler like the one Neon uses | All passed |
| The public site: whole path, `verify.py`, delete | 12 of 12, [`smoke_production.json`](../evidence/smoke_production.json) |
| A real live run on the public site: 20 rows, 4 changed, 2 repaired, 2 originals put back. The site was deployed again in the middle and carried on | PASS, [`live_production.json`](../evidence/live_production.json) |
| Send the clean run A file back to Adaption, from our test server | Accepted as dataset `e083aa94-dcdc-447b-8d22-450735a406ef` |
| Browser tests against the public site | 16 passed, 2 skipped because they need a local setup |
| Browser tests: desktop and a 360 px phone, keyboard only, axe WCAG AA | 20 of 20 passed |
| The checker broken on purpose in eight ways | All eight caught, [`break_checker.json`](../evidence/break_checker.json) |
| The run A result, downloaded and rechecked with `verify.py` | PASS, 300 rows |
| Secret scan and dependency audit | Run on every push, see the Actions tab |

## Blind tests

Each set has 600 made-up rows: 300 honest rewrites and 300 with one planted change. Each was committed to git before its first score.

| | Set 1, first score | Set 2, first score |
|---|---|---|
| Checker | version 1 | version 2 |
| Caught by code | 232 of 300 (77.3%) | 225 of 300 (75.0%) |
| Unsure, so judges or a person look | 46 (15.3%) | 73 (24.3%) |
| **Missed** | **22 (7.3%)** | **2 (0.7%)** |
| Untouched rows wrongly flagged | 0 of 300 | 0 of 300 |
| Untouched rows that need a closer look | 24 (8.0%) | 59 (19.7%) |
| File | [set 1](../evidence/heldout_code_only.json) | [set 2](../evidence/heldout2_code_only.json) |

Set 1 missed our target of 98% caught. It showed two gaps: an added "not", and a counted thing that changed ("books" to "boxes").
We fixed both. Set 1 was then no longer unseen, so we wrote set 2 with new subjects and scored that once. The price of the fix is
visible too: more honest rows now need a closer look.

### Set 2 again, with the AI judges and repairs

| | Code only | With the agents |
|---|---|---|
| Caught | 225 of 300 (75.0%) | 272 of 300 (90.7%) |
| Sent to a person | 73 (24.3%) | 20 (6.7%) |
| **Missed** | **2 (0.7%)** | **8 (2.7%)** |
| Untouched rows wrongly flagged | 0 of 300 | 0 of 300 |
| Untouched rows sent to a person | 59 (19.7%) | 0 of 300 |

**This misses our target of 98% caught.** 97.3% were caught or sent to a person. The judges are a trade: they settled every honest row that code
was unsure about, so nobody has to read those, but both judges wrongly accepted 6 more changed rows. All 8 misses are an added "not" or a
swapped thing, such as "17 cars" turned into "17 goats". Every changed digit, link and label was caught. We did not tune anything
after seeing this. [All the misses](../evidence/heldout2_agents.json)

- **Repairs:** the agent repaired 230 rows. All 230 hold the original facts when checked again, but a repair is only accepted after that same
  check, so this shows that the rule holds and not that every sentence reads well.
- **Time:** 42 minutes for 600 rows, or about 70 minutes for 1,000. Nearly all of it is waiting, because Adaption's Free plan allows 25 model calls a minute.
- **Cost:** 961 calls and 502,866 tokens. Even at the highest price we pay per token, that is about 0.4 credits for 1,000 rows. This is our
  calculation from Adaption's price list, since the replies do not state a cost.

## Many people at once

20 people, each with a 5,000-row file, on a 4-core container with a local Postgres. This is not the public server.

| | Before | After |
|---|---|---|
| Finished without an error | 20 of 20 | 20 of 20 |
| Time until the checks finished, p50 / p95 | 72.9 / 76.7 s | 57.5 / 64.9 s |
| Peak server memory | about 550 MB | 213 MB |
| File | [before](../evidence/load_local_before.json) | [after](../evidence/load_local.json) |

"After" reads two uploads at a time. The slowest upload waited 43 seconds for its turn. One person alone: 5,000 rows in about 3 seconds.

## What went wrong, and what we did

| What we saw | Cause | Fix |
|---|---|---|
| A repair in a real run had the right number and link, but still said "I don't have access to the specific store policy". Code passed it. | Code can see values, not meaning. | A repair now needs the code check and both judges. |
| 25 "repairs" were copies of the original answer. | The repair model took the short way. | Code counts a copy as "original restored". We changed the model. |
| One test run crashed once and passed about 80 times after. | Not proven. Later we found threads sharing one database session, which can cause this. | Threads now get plain values only. No crash since. |
| The first load test failed for all 20 people. | The test database had stopped. | Restarted it and ran again. |
| Those errors wrote dataset rows into the log. | The database library adds values to its messages. | Values and messages are hidden. A test checks it. |
| The second Adaptive Data run was refused. | Adaption allows a few launches an hour, and an estimate counts as one. | Our script waits as long as Adaption asks. The site no longer asks for an estimate first. |
| The new call limiter could wait forever. | Rounding gave a wait of zero. | Fixed before release. Its own test caught it. |
| Checking 5,000 rows took 7 seconds. | Slow number search. | About 3 seconds now. |
| "Delete now" failed in one setup. | A request without a length was refused. | Fixed, with a test. |
| The first two deployments failed. | The database address was not set yet. | Set by the owner. The next one started. |
| On the live site, a file that needs no AI model waited 74 seconds before anything happened, while the server was idle. | There were three workers, and three other runs held them all while they waited for models. | One worker now only takes work that needs no model, two only take the first step of new files, and 4 of the 24 model calls a minute are kept for that step. A test repeats the case. It fails on the old code. |
| Our browser tests on the live site sometimes used the AI models, and so used up calls meant for visitors. | The page said "This server uses code only" for a moment, until its settings had loaded. On the public site that was not true, so a file added in that moment could have gone to the models. | Until the choice is on screen, the page says it is loading and files really are checked by code only. A test holds the settings back and checks this. |
| With three browsers watching at once, the free server reached its limit of 0.15 of a processor, and checks took over 30 seconds. | The live progress stream asked the database six questions twice a second for every viewer. | It now asks one small question and counts only after something changed. Speed still depends on the free server, so our browser tests visit the public site one at a time. |
| Long answers could not be scrolled with a keyboard. | The box could not be focused. Found by axe on the real run A rows. | Fixed. |
| The first public smoke test failed one check of 12. | The check was wrong: it expected a run link to be refused to others. Links are private because they cannot be guessed, and the page says so. | The check now tries a wrong link. |

## A miss we know about

In run A, 13 rows were repaired. We read all of them. Row 189 has the right number of days and the right link, but it still says "I don't
know which specific store you purchased the printer from". Code and both judges passed it. We left it in the published result.

In run B, row u0271 has the right verdict and total, but they sit inside what looks like internal notes comparing four draft answers.
Unflip compares the verdict and the total, so it keeps this row. It does not check that an answer still has its three-line format.

## Run B, checked two ways

Unflip and the separate script `bench/count_drift.py` both found 104 changed rows: 4 invoices and all 100 policy answers. We read every
invoice that changed. In all four, our arithmetic shows the original was right.

## Not tested yet

- Several live runs at once on the public site. Adaption allows our account only a few launches an hour.
