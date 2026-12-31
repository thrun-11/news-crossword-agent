# A crossword engine that learns from its readers

**Result.** On three days of news it had never seen, the trained creator got every reader to 5 or 6 words in **9 of 9 games**. The untrained creator managed **2 of 9** on the same days, from the same pool of candidate clues.

| Training round | Clue mix* | Scores |
|---|---|---|
| 1 · Dec 20 | 2 / 2 / 2 / 2 | 4, 5, 4 |
| 2 · Dec 21 | 3 / 2 / 1 / 2 | 5, 3, 5 |
| 3 · Dec 22 | 4 / 1 / 1 / 2 | 5, 5, 6 |
| 4 · Dec 23 | 4 / 1 / 1 / 2 | 5, 5, 6 |
| 5 · Dec 24 | 4 / 1 / 1 / 2 | 5, 5, 6 |

| Final puzzle | Trained | Untrained |
|---|---|---|
| 1 · Dec 27 | 5, 5, 6 | 4, 4, 4 |
| 2 · Dec 28 | 5, 5, 6 | 4, 5, 5 |
| 3 · Dec 30 | 5, 5, 6 | 4, 7, 4 |
| On target | 9 of 9 | 2 of 9 |

\*Clues from headlines / sports / entertainment / current affairs articles. Scores are words solved by the sports, entertainment and current affairs fan.

## How it works

The creator reads one day of full articles and drafts dozens of clues, checking that each answer appears in its source. A clue is either answerable from a headline, so every reader has a chance, or only from inside an article, so it favours that topic's fan. A backtracking search fits eight into the grid.

What it learns is **how many clues to take from each group**. After every round it reads the three scores, forecasts the effect of swapping one clue between groups, and makes the swap that most helps the worst-placed reader. If no swap helps, it changes nothing.

## Key choices

- **Models write and guess. Ordinary code does the rest.** The grid, rules, scoring and learning are plain Python, so every change the creator makes can be explained and repeated.
- **Different models write and play:** DeepSeek V4.1 Flash and GLM 4.7. A single model can solve a poor clue just because it shares the writer's habits.
- **The answer key stays with the referee.** The player sees only the blank grid, the clues and its permitted reading.

## What I rejected

- **Nemotron 3.5 Super for both roles.** This was my first prototype. It worked, but had the shared-habits problem.
- **GLM 5.3.** It wrote the best clues I saw, but was often rate limited, and as a reader it once solved all eight.
- **Starting from a 4 / 1 / 1 / 2 mix.** My first design did. That mix already gives the readers 5, 5 and 6 solvable clues, so the answer was built in.
- **Fine-tuning a model.** Five rounds is far too little data.

## Did it really improve?

Yes, but narrowly. Against the untrained creator, 7 of 9 results moved closer to the target, 2 tied and none got worse. Three limits matter:

- **It learned the mix, not the craft.** In the final puzzles, readers solved all 48 clues whose source they could read and none of the others. The creator learned how many clues each reader can look up, not how to write harder or easier ones.
- **The starting point affects the size of the gain.** I moved to an even start after seeing that 4 / 1 / 1 / 2 already worked. Training then found its own way back to that same mix.
- **The sample is small:** three days and nine games.

## Where the player is unlike a real person

- It has the day's news open while it solves. People rely on memory.
- It gets a shortlist of words of the right length from its own reading. I added this during development because it kept guessing words that did not fit.
- It makes all its guesses up front, most confident first, with one try per word. A person would go back once crossing letters appeared. Its misses also tend to bunch at the end, so giving up rarely costs it anything.
- All three readers are the same model with the same general knowledge. Only their reading and patience differ.

## What I would do next

Let the creator learn how hard each clue is, not just where it comes from. I would also widen the filter on subject matter: it blocks death and crime, but two clues in the third puzzle touch on religious and political disputes.
