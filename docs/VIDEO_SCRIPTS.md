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
| The diagram, one box at a time. | One rule shapes Unflip. An agent can never mark its own work as passed. An agent suggests what to protect, and you confirm it. Code checks every row. Two different judges read only what is unclear, and an investigator tries to prove them wrong. Every repair is checked again. And whatever is left comes to you. |
| Run it live, 20 rows, with the real dataset ID. "Waiting time cut". | This is a real Adaptive Data run on the public site, with its real dataset ID. Adaption rewrites twenty answers while we wait. |
| "These should never change", then one click. | When they come back, an agent suggests what must never change: the verdict, the total, the category. You confirm it with one click. |
| Rows being checked and repaired. | Code then compares every row with your original. Anything that changed goes to a repair agent, and its work is checked again. |
| The result, then a row. | Here, four of the twenty answers had changed. One was repaired. In the other three, your original went back. |
| Run C, row 28, on public data. | This is public data that other people wrote. Here, both judges said nothing had changed. The investigator chose its own checks, and found that most had become all. The repair did not convince the judges, so your original answer goes back in. |
| Run A, row 109: two tries, then the original. | This repair brought back the right number and link, but the check was not sure about the rest. The agent tried again. Still not sure. So your original answer goes back in. |
| The agent table from the run A result. | The page also shows what every agent did: which model it used, how many calls it made, how many retries, and how many tokens. |
| A made-up file of 10,000 rows. The server is killed, then started. "Waiting time cut". | Now we stop the server in the middle of a check. Finished rows are already saved. We start it again, and it carries on. |
| The test run. | More than two hundred tests run on every change. Some of them crash it on purpose, at every step. |
| The third blind test. | We also planted three hundred changes in a file and tested ourselves blind. The two judges alone would have missed eighteen. With the investigator, three got past us. And we publish every one of them. |
| `verify.py`: PASS. Change one digit: FAIL. | And you do not have to trust us. Run one script, offline. Pass. Change a single digit. Fail. |
| The name and address. | Better answers, and still your answers. That is Unflip. |
