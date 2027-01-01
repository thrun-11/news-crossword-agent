# Would rehearsing clues with a stand-in for each reader help?

Version 3's final puzzles came out too hard, so I tried one fix before submitting. DeepSeek, the creator's own model, played each of the three readers. It read what that reader would read, kept short notes, then tried every clue twice from the notes. How often it solved a clue became a seventh signal for the learner.

I tested this on the 288 saved puzzles from test 3, with the saved games by the real readers. I set the pass mark before seeing any results, and both parts had to hold.

| | Needed | Result |
|---|---:|---:|
| Drop in forecast error (log loss) after five rounds | 0.03, with a range above zero | 0.023 (0.014 to 0.031) |
| More games on target, picking the best 6 of each day's 24 puzzles by forecast | 5 points | 0 points (-2.4 to 2.2) |

It failed both, so version 3 stays as it is. The stand-ins did predict the readers slightly better, but the puzzles picked with them did no better.

The second check could have shown a gain. A near-perfect forecast, built from how the same reader did on the same clue in that day's other puzzles, raised games on target from 53% to 63%.
