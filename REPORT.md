# A crossword creator that learns what its readers can solve

**Result.** Learning from play put more games on the 5–6 target in two separate tests: **34% to 52%** with one set of AI readers, and **39% to 53%** with another. Each test used 12 unseen days and 864 games, with the plan published first. The three final puzzles did much worse, with **2 of 9** games on target.

|  | Version 1 | Version 2 | Version 3, submitted |
|---|---|---|---|
| Readers | News open | From memory, Nemotron | From memory, Qwen4 |
| On target before, after | 2 of 9, 9 of 9 | 34%, 52% | 39%, 53% |
| Miss cut by (95% range) | not tested | 0.45 (0.30 to 0.62) words | 0.32 (0.11 to 0.52) words |
| Three final puzzles | 9 of 9 | 3 of 9 | 2 of 9 |

| Version 3 training | 1 · Oct 4 | 2 · Oct 5 | 3 · Oct 6 | 4 · Oct 7 | 5 · Oct 8 |
|---|---|---|---|---|---|
| Words solved* | 5, 7, 5 | 5, 4, 3 | 2, 6, 4 | 5, 5, 6 | 7, 5, 6 |
| Creator expected | 3.4, 3.8, 4.0 | 5.5, 5.6, 5.6 | 5.5, 5.6, 5.5 | 5.2, 5.3, 5.4 | 5.2, 5.2, 5.4 |

\*By the sports, entertainment and current affairs fan. Versions 2 and 3 have different readers, so compare trained with untrained, not one version with another.

## How it learns

Every attempt by a reader is evidence: this reader, this kind of clue, solved or not. After each round the creator updates a small statistical model of what makes a clue solvable, then picks the eight clues most likely to put all three readers on 5 or 6. It starts knowing nothing. In version 3 it learned to rely most on its own blind test solver, and then on whether a story is from the reader's own subject.

## Key choices

- **Readers solve from memory.** They read the news, note what a person would remember that evening, then lose the paper. They fill in the word they are surest of first, and they do give up.
- **Every clue is test-solved blind,** as real crossword editors do. While building version 2, readers got 87% of the clues the test solver always solved and 11% of those it never solved.
- **Statistics do the learning, not a language model.** Five rounds give about 120 attempts: enough for six numbers, far too few for fine-tuning. I can explain every change it makes.
- **Different models write, review and play:** DeepSeek V4.1 Flash, GLM 4.7 and Qwen4 35B.

## What I rejected

- **Version 1.** Its readers could look everything up, so its perfect 9 of 9 meant nothing.
- **Letting the creator rewrite its own instructions.** The notes looked sensible but did not help: 55% of games on target without them, 46% with them.
- **Three other clue writers.** None was clearly better than DeepSeek, and the cheapest ran short of usable clues.

## Did it really improve?

Yes, in both tests, though nearly half of all games still miss. Version 3 is not clearly better than version 2. It shows the method also works with a second reader.

**The final puzzles came out too hard.** Readers solved 2, 4, 4 (Oct 9), then 7, 5, 4 (Oct 22), then 3, 2, 5 (Jan 1). Version 2's finals were weak too, and my tests say two sets this poor should happen only about 2 times in 100, so I don't put it down to luck alone. The creator expected 5.3 words here and readers solved 4.0. Five of the six creators I trained for the tests were too hopeful in the same way. I kept these puzzles because I had promised to submit the first valid ones. Then I tested one fix on saved games: rehearsing each clue with a stand-in for each reader. Its forecasts got slightly better, but the puzzles it picked did not, so I left it out.

**I broke my own rule to make version 3.** I had published that there would be none. Then version 2's finals hit 3 of 9, and a side trial suggested other readers behaved more like separate people. I published the change before testing it, and committed to submitting version 3 whatever happened.

## Where the player is unlike a real person

All three readers are one model, so they share general knowledge and can fail a clue for the same odd reason. They sometimes blank on an answer anyone would know. And they cannot say whether a puzzle was fun, so the creator never learns that.

## What I would do next

First, make the creator correct for its own optimism, and test that on new days. More training rounds and a second test solver barely improved its forecasts on saved games. Then learn from people. A few real solvers would show which clues are fun as well as fair.
