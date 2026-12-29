# Video scripts

Every number spoken here is in `evidence/`. If waiting time is cut, the screen says "waiting time cut". The voice is generated with ElevenLabs.

## Pitch, 60 to 90 seconds

| On screen | Voice |
|---|---|
| A real invoice row. The verdict reads CORRECT, then the rewritten answer flips it. | This invoice adds up, and the answer in the training file says so. Correct. Then Adaptive Data rewrote that answer, to make it better. Now it says incorrect, with a total that is wrong. |
| The numbers on the front page. | We ran three hundred rows through it. Every one-word label came back right. But six invoice verdicts flipped, and all one hundred store answers lost their link. The quality score still went up. |
| The run B number. | So we ran it again, with written rules not to change them. One hundred and four answers changed anyway. |
| A real result, then one changed row. | Unflip compares every new answer with your original. Code checks each row. Two different AI judges read only what code cannot settle. And a repair counts only when the code and both judges agree. |
| Download, then a terminal: PASS. | You get back a clean file, and a small script that checks it again on your own computer. |
| The name and address. | Better answers, and still your answers. That is Unflip. |

## Walkthrough, 2:30 to 2:50

| On screen | Voice |
|---|---|
| The diagram. | One rule shapes Unflip. An agent can never mark its own work as passed. Agents suggest, code checks, and a person decides whatever is left. |
| Run it live on 20 rows, with the real dataset ID. "Waiting time cut". | This is a real Adaptive Data run on the public site. That is its dataset ID. When the answers come back, an agent suggests what must never change, such as verdicts, totals and links. You confirm it with one click. |
| The finished live run. | Code then compares every row with your original. Anything that changed goes to a repair agent, and its work is checked again. |
| A row from our blind test where the judges disagree. | Here the two judges disagree. They are different models, and one vote never decides. So the row comes to you, and until you choose, the clean file keeps your original answer. |
| A row in run A where two repairs did not pass. | This repair brought back the right number and link, but the check was not sure about the rest. The agent tried again. Still not sure. So your original answer goes back in. |
| Stop the server during a check, start it, the check finishes. | Now we stop the server in the middle of a check. Finished rows are already saved. We start it again, and it carries on. |
| The test report. | We also planted three hundred changes in a file and tested ourselves blind. With the judges, eight got past us. That misses our own target, and we publish every one of them. |
| `verify.py`: PASS. Change one digit: FAIL. | And you do not have to trust us. Run one script, offline. Pass. Change a single digit. Fail. |
