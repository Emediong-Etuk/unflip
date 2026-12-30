# Test report

All runs are from 29 December 2026 unless a line says otherwise. Failures are listed with what fixed them.

## What passes now

| Check | Result |
|---|---|
| Backend tests: checker, file reading, agents, crash recovery, API | 280 passed on SQLite. An earlier version, with 239 tests, also passed on Postgres 16 |
| Pipeline and API tests on Postgres 16, through a pooler like the one Neon uses | All passed |
| The public site: whole path, `verify.py`, delete | 12 of 12, [`smoke_production.json`](../evidence/smoke_production.json) |
| A real live run on the public site: 20 rows, 4 changed, 2 repaired, 2 originals put back. The site was deployed again in the middle and carried on | PASS, [`live_production.json`](../evidence/live_production.json) |
| Send the clean run A file back to Adaption, from our test server | Accepted as dataset `e083aa94-dcdc-447b-8d22-450735a406ef` |
| Browser tests against the public site | 18 passed, 2 skipped because they need a local setup |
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

### Set 3, written because of what set 2 showed

Two judges can be wrong together, so we added the investigator, an agent that picks its own tools. Set 2 was no longer unseen, so we wrote set 3.

| | Code, first score | Code, after a fix | With all the agents |
|---|---|---|---|
| Caught | 217 of 300 (72.3%) | 217 (72.3%) | **297 (99.0%)** |
| Sent to a person | 80 (26.7%) | 80 (26.7%) | 0 |
| **Missed** | **3 (1.0%)** | **3 (1.0%)** | **3 (1.0%)** |
| Untouched rows wrongly flagged | **70 of 300** | 0 | 1 |
| Untouched rows sent to a person | 36 | 36 | 0 |
| File | [first](../evidence/heldout3_code_only.json) | [after](../evidence/heldout3_code_only_after_fix.json) | [agents](../evidence/heldout3_agents.json) |

- **The first score was poor.** Three short remarks repeated in the file, and the built-in rules took them for fixed labels. So every reworded
  remark counted as a change. We fixed that. **For the code, set 3 is therefore no longer unseen. For the agents it was:** nobody had seen an agent score on it.
- **The investigator made the difference.** The two judges alone would have kept 18 changed rows. It stopped 15 of them. It also settled 15 rows
  where the judges disagreed, all of them really changed. It looked at 66 rows and used 20 different orders of steps.
- **The 3 misses never reached an agent.** Code had already passed them: "needs volunteers" became "**Not needed:** volunteers". This is a gap in the checker.
  We have not fixed it, because a fix made after seeing the answer would need a fourth set to prove anything.
- **The one wrong flag:** "refused" became "Category: refused". In the real product the worst result of such a flag is that the original answer goes back.
- **It costs time:** 61 minutes for 600 rows and 1,193 calls, against 42 minutes and 961 calls for set 2.
- We stopped one agent run on this set before it ended, without seeing a result, because we gave the investigator more to do. The score above is the first one we saw.
- This beats our target of 98% on made-up rows. It says nothing certain about your data.

## Real public rows, run C

300 rows that other people wrote, from GSM8K, Banking77 and Dolly 15k, with default settings. We wrote [the counting rules](../bench/count_real.py) before we saw the result.

| | Changed |
|---|---|
| Bank labels | 20 of 100. In 6 of them, `getting_virtual_card` became `get_virtual_card`, which is not in the list of labels |
| Final answers in maths | 2 of 100. In one of them the new answer may well be the better one |
| Reading answers that contain a number | 12 of 51 lost at least one. Several of the new answers are better, for example a wrong date was put right |

These rows also showed two faults in our checker that made-up rows had not: `4*3` was read as 43, and maths such as `$24 \div 3$` as 24 dollars. Both are fixed, with tests.

### The same rows through all of Unflip

**First try.** [Every row and every vote](../evidence/run_c/unflip_first_try.json). It took 47 minutes and 816 agent calls.

| | Ended as |
|---|---|
| 100 maths answers | 93 repaired, 7 originals put back |
| 100 bank labels | 80 kept, 20 originals put back |
| 100 reading answers | 56 kept, 5 repaired, 29 originals put back, 10 for a person |

- **It found something we had not looked for.** All 100 maths originals end with a line such as `#### 76`, which this dataset uses to mark the final answer. None of the
  new answers has it. The number is still in the text in 98 of them, but a script that looks for that line finds nothing. We counted this after seeing the result, so it is not one of our planned counts.
- **The investigator is strict on long answers.** It looked at 56 reading rows and flagged 19. Some changes are real: "most of the other 24" became all 24, and a horse became a pony.
  Others are small details left out, such as "often" or "mathematical". 18 of the 19 originals went back. That is safe, but it can throw away a better new answer. You can still choose the new answer in each row.

### Making the investigator less strict, and testing that blind

The numbers above are from its second version. We then gave it a third verdict: only a side detail differs. Then the judges' decision stands.

| | Result |
|---|---|
| The 19 rows it had flagged, seen before | 7 still flagged, each for a concrete difference ([first try](../evidence/long_answers_practice1.json), [final rule](../evidence/long_answers_practice2.json)) |
| [Blind test](../evidence/long_answers_blind.json): changes planted in long real answers | **35 of 36 caught, 1 missed.** Code settled 4 more by itself |
| The same answers without a planted change | 0 of 26 flagged |
| [The rows of set 3 that code cannot settle](../evidence/heldout3_investigator3.json), seen before | 80 of 80 planted changes caught, 0 of 36 untouched rows flagged |

- The first try called a horse that became a pony only a detail. The final rule says that a swapped thing is always a change.
- The miss: a new "not" in "not highly integrated and stable", in a part that the original answer never spoke about.
- This tests the investigator alone, as if both judges had already been fooled. [The rows and rules](../bench/long_answers.py) were committed before the first score.
- The 26 answers are ones that the older version had also kept, so they are easier than average. The planted changes follow two simple patterns, a new "not" and a swapped name.

### The second try went badly, and showed two more faults

[Second try](../evidence/run_c/unflip_second_try.json), with the investigator's new rule: 57 minutes, 837 agent calls.

| | Ended as |
|---|---|
| 100 maths answers | **0 repaired, 100 originals put back** |
| 100 bank labels | 80 kept, 20 originals put back |
| 100 reading answers | 62 kept, 17 originals put back, 21 for a person |

- **No maths answer could be repaired.** This time the agent that suggests what to protect also asked for the whole stated answer, word for word. No rewrite of a long answer
  can pass that. Code now leaves such a field out when the answers are long.
- **20 of the 21 rows for a person were there by mistake or bad luck:** a judge had joined real quotes with "...", and we wanted one unbroken quote. Now every piece must be in the text.
  Of the 22 votes that did not count, 18 were real quotes. The other 4 still do not count.
- **The investigator did well.** Among others it found 20% that became 22 to 23%, "most" that became all, and an age of 143 that became 144. Both judges had missed the first two.
- Both faults came from real, long answers. Our short made-up rows had not shown them.

### The third try, after both fixes

[Every row and every vote](../evidence/run_c/unflip.json). 41 minutes, 693 agent calls. This is the second example on the site.

| | First | Second | **Third** |
|---|---|---|---|
| Maths answers repaired, of 100 | 93 | 0 | **94**, each with its own last line back |
| Reading answers kept or repaired, of 100 | 61 | 62 | **78** |
| Reading answers where the original went back | 29 | 17 | **13** |
| Reading answers for a person | 10 | 21 | **9** |
| Rows the investigator flagged, of those it read | 19 of 56 | 12 of 95 | **6 of 55** |

- The same 20 bank labels changed each time, and the originals went back.
- **Two tries before this one were worse, and we changed the program after seeing them.** So these rows are not a blind test.
- The agents do not say the same thing each time. The rows that code cannot settle can end differently in the next run.

## A refresh right after a click

On 30 December one browser test failed once on the live site and passed when we ran it again. We looked for the cause instead of trusting the second run.
When a person pressed "Check my data" and refreshed before the request arrived, the browser cancelled it, and they had to press again. No data was lost.
With a connection that holds the click for 0.6 seconds, 0 of 8 clicks survived a refresh. After the fix, 8 of 8 did.

## A quick click on a filter was lost

Also on 30 December, while taking pictures of the live site: a filter pressed before the first list had loaded looked pressed, but the old rows stayed.
The guard against double clicks threw the second click away. Now the last click wins, and a browser test with a slow answer checks it. That test fails on the old code.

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
