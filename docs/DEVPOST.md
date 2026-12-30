# Devpost text

**Name:** Unflip

**Tagline:** Adaptive Data rewrote your answers. Unflip finds the ones it changed.

**Try it:** https://unflip.onrender.com (free hosting, so the first visit can take about a minute)

**Code:** https://github.com/Emediong-Etuk/unflip

**Videos:** [the pitch, one minute](https://unflip.onrender.com/videos/pitch.mp4) and [the walkthrough, two and a half minutes](https://unflip.onrender.com/videos/walkthrough.mp4)

**Licence:** MIT

**Built with:** Adaption Adaptive Data, Adaption hosted models, Python, FastAPI, Postgres on Neon, Polars, React, TypeScript, Tailwind CSS, Playwright, Docker, Render, ElevenLabs (the voice in the videos), Claude Code (used to build it)

## Inspiration

Adaptive Data improves a training set by writing a new answer for every row. We wondered whether the new answer still says what the old one said. So we ran 300 rows through it. Every one-word label came back right. But 6 invoice verdicts flipped from CORRECT to INCORRECT, and all 100 store answers lost their link. Adaption's own quality score still went up, from 7.0 to 8.1.

We ran the same rows again with written rules not to change labels, verdicts, numbers or links. 104 of 300 answers changed anyway.

Those rows were made up, so we also ran 300 public rows that other people wrote. 20 of 100 bank labels changed, and 6 of the new labels were not in the list of allowed labels at all. All 100 maths answers lost the last line, such as "#### 76", that marks the final answer in that dataset, although only 2 final numbers changed. Unflip put that line back in 94 of the 100. Some reading answers got better.

This was one run of each. Other people's runs vary a lot, and some lose very little.

## What it does

Drop in your Adaption export. There is no account.

1. An agent suggests what must never change, such as the verdict, the total or the link. You confirm it with one click.
2. Code compares every row with your original.
3. Two different AI judges read only the rows code cannot settle. An investigator then picks its own tools to prove them wrong. What it cannot settle comes to you.
4. A repair agent puts back what changed. Every repair is checked again by code and both judges. If it does not pass, your original answer goes back.
5. You download a clean file, a report, and a small script that checks the result again on your own computer, offline.

You can also start a real 20-row Adaptive Data run from the site, or send the clean file back to Adaption, ready for training.

## How we built it

One rule shaped it: **an agent can never mark its own work as passed.** Code decides every row it can. To keep a row that code cannot settle, two judges must agree and the investigator must fail to prove them wrong. A repair needs code and both judges, and a person decides the rest.

The checker is plain Python with no AI in it. The agents use models hosted by Adaption, and the two judges are different models. Every step is saved in Postgres, so a run carries on after the server is killed. In our video we kill it with 2,535 of 10,000 rows done, and it finishes all 10,000.

## The agents and their tools

- **Contract agent.** Reads a sample and suggests what must never change. *What checks it:* You confirm it.
- **Judge A and Judge B, two different models.** Read the rows code cannot settle, without seeing each other's vote. *What checks it:* One vote can never keep a row, and a quote that is not in the text cancels the vote.
- **Investigator.** Looks again when both judges would keep a row, or disagree. It picks from five tools, up to five steps, and sends a change to be repaired. *What checks it:* It can never approve a row. Its finding only leads to a checked repair or your original answer.
- **Repair agent.** Rewrites a changed answer so the original facts are back. *What checks it:* Code, then both judges.

The orchestrator decides which agent runs next and calls the tools: Adaption uploads, Adaptive Data runs, exports, scores and hosted models. One agent, the investigator, also chooses its own tools and their order. Its tools only read the two texts of one row, because those texts come from other people's files, and an instruction hidden in a row must not be able to make anything happen.

After one click to confirm, the run needs nobody until it ends. We chose limited freedom on purpose: an agent that could approve its own repair would have the same problem we set out to catch.

When something goes wrong: replies must fit a fixed schema and get one retry, calls stay under the rate limit, a slow repair or contract model is replaced by a spare, and if every model is down the run still finishes with code and leaves the open rows to you.

## Run it yourself

`docker compose up`, then open http://localhost:8000. Without a key it uses code only. Set `ADAPTION_API_KEY` to switch the agents on.

## Challenges

- Code can see that a number is back, but not what a sentence means. One repair had the right link and still said it did not know the store's policy. Now code and both judges must agree on every repair.
- Our first blind test missed 22 of 300 planted changes. We fixed the causes and made a new test set, saved before its first score.

## What we are proud of

In our third blind test, with all the agents, Unflip caught **297 of 300** planted changes and left nothing for a person. The two judges alone would have missed 18. The investigator stopped 15 of those by choosing its own checks. One of the 300 untouched rows was wrongly flagged.

We also publish the results that do not flatter us. In the second blind test, before the investigator, we missed 8. In the third, our code first flagged 70 honest rows by mistake, until we fixed the cause. These tests use made-up rows.

The agents cost time. Code alone also missed 3 in the third test, but it left 116 of the 600 rows for a person to read. With the agents nobody reads any, and the run takes an hour, because Adaption's Free plan allows 25 model calls a minute. If you would rather read the unclear rows yourself, tick "code only".

## What we learned

A better quality score does not mean the answer stayed the same. Those are two different questions, and training data needs both.

## What is next

Catching the kinds of change we still miss, such as "needs volunteers" becoming "Not needed: volunteers", then preference pairs.

## Limits

On long answers the investigator was too strict at first: in the public data it flagged 19 of 56, some only for a small detail that was left out. Now it tells a side detail from a change. In a fourth blind test, on long real answers, it caught 35 of 36 planted changes and flagged none of the 26 answers without one.

Unflip shows that an answer was preserved, not that it was true. A changed answer is not always a wrong one, so you have the last word on every row. Unflip is independent and is not made by Adaption.
