# Decisions

| Decision | Why |
|---|---|
| Compare with the original answer, never judge truth | The original is the only thing the user has already approved. Unflip says "changed", not "wrong". |
| Rows that need a person keep the original answer in the clean file | A half-finished review must not put a changed answer into training. |
| Restore the whole answer, not just the changed line, when repair fails | Putting back `VERDICT: CORRECT` above a rewritten reason that argues for INCORRECT makes a row that contradicts itself. |
| Code first, models second | Code is free, repeatable and can be rerun by anyone. Models only see what code cannot settle. |
| The two judges must be different models | Two copies of one model make the same mistakes. |
| Agreement moves a row, disagreement does not | A split vote is a sign the question is hard, so it goes to a person. |
| `verify.py` is generated from the checker | A second hand-written copy would drift. CI fails if it is out of date. |
| Label drift is counted two ways | An answer that says "This is billing" has not kept the bare label `billing`, but the word is still there. We publish the strict count and the count where the word is gone, so the headline cannot be inflated by format alone. |
| The benchmark is made up, by a seeded script | Everyone can rebuild it, and no private or unlicensed data is copied. |
| The held-out set was frozen before scoring and not used for tuning | The first score is below our target. It is published as it was. |
| Third-party audits are linked and credited, not copied | Two of the repositories have no licence. |
| A repair needs the code check and both judges | On the real run, some repairs had the right number and link but still said the policy was unknown. Code alone passed them. |
| A repair that only copies the original counts as "original put back" | Calling it a repair would make the repair agent look better than it is. |
| The site does not ask Adaption for an estimate before a live run | An estimate counts toward the few launches allowed each hour. The price is known: 1 credit for up to 100 rows. |
| Spending on our key has a lifetime limit | The site stays up for days, and a daily limit alone would slowly spend more than was agreed. |
| Postgres is the queue | One database holds the work and the state together, so they cannot disagree. No second service to run. |
| The database is on Neon, the site on Render | Render allows one free database per workspace and ours was taken. Both run in Frankfurt. The app uses Neon's pooled address, and creates its tables through the direct one, as Neon advises. |
| Two uploads are read at a time | With 20 people at once, memory peaked at about 550 MB. It is now 213 MB. |
| JSON numbers become text in the clean file | Rewriting `1.10` as `1.1` would be the kind of silent change this product exists to catch. |
| "See a real result" opens a private copy | Visitors can decide rows and download without affecting each other. |
| No accounts, chat, images or preference pairs | They do not help answer "did my answers change?". |
| The investigator can only make a decision stricter | An agent that picks its own steps is useful for finding things. Letting it approve rows would add a new way to be wrong. |
| Its tools are plain code that reads one row | The row may hold text that tries to give it orders. There is nothing harmful it could be told to do. |
| The investigator tells a side detail from a change | On real long answers it first flagged 19 of 56, many only for a detail that was left out, and good new answers were lost. A swapped thing or a contradiction is always a change. It still cannot keep a row that the judges did not keep. |
| The site keeps itself awake until 8 January, the last day of judging | A judge should not wait a minute for a sleeping server. Render's free hours are shared by all of the owner's free sites, so it stops then. |
| Run C uses three public datasets | They are openly licensed, and other people wrote the answers. We drew the rows and wrote the counting rules before seeing the result. |
| Files that another tool rewrote work too | Name the new column `new_answer`. We did not test this beyond the file reader, so we do not advertise it. |
