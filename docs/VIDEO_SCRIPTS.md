# Video scripts

Every number spoken here is in `evidence/`. If waiting time is cut, the screen says "waiting time cut".

## Pitch, about 75 seconds

| Seconds | On screen | Voice |
|---|---|---|
| 0–10 | One invoice question. The verdict card reads CORRECT. | This invoice adds up. The answer in the training file says so: correct. |
| 10–22 | The rewritten answer types out. The card turns to INCORRECT. | Adaptive Data rewrote the answer to make it better. Now it says incorrect, with a total that is wrong. |
| 22–38 | The landing page numbers. | We ran 300 rows through Adaptive Data. Labels came back perfectly: none of 100 changed. But 6 of 100 invoice verdicts flipped, and all 100 store answers lost their link. The quality score still went up, from 7.0 to 8.1. |
| 38–58 | Drop the export, confirm, watch the grid. | Unflip compares every new answer with the original. Code checks each row. Two AI judges read only what code cannot settle. A repair counts only when code and both judges agree. |
| 58–68 | The report, then a terminal: PASS. | You get a clean file, and a small script that checks it again on your own computer. |
| 68–75 | The name and address. | Better answers, and still your answers. That is Unflip. |

## Walkthrough, 2:30 to 2:50

| Seconds | On screen | Voice |
|---|---|---|
| 0–20 | The diagram from the README. | One rule: an agent can never mark its own work as passed. Agents suggest, code checks, and a person decides what is left. |
| 20–55 | Run it live on 20 rows. Real dataset ID. "Waiting time cut". | This is a real Adaptive Data run, with its dataset ID. When it returns, an agent proposes what must not change, and we test that proposal on every row before you confirm it. |
| 55–80 | A row where the judges disagree. | The judges are two different models. They disagree here, so nobody wins: the row comes to you, and the original answer stays in the file. |
| 80–105 | A repair that fails, retries, and falls back. | This repair had the right number and link, but the text still said the policy was unknown. Code passed it. The judges did not. After two tries, the original goes back. |
| 105–125 | Stop the server during a run, start it, the grid continues. | We stop the server in the middle. Every row is already saved, so the run carries on. |
| 125–145 | Tests and the blind benchmark, with the misses. | We planted 300 changes in a file the checker had never seen, and we publish what it missed. |
| 145–165 | `verify.py`, PASS. Edit one digit, FAIL. | And you do not have to trust us. Run one file, offline. Pass. Change one digit. Fail. |
