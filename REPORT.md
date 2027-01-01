# A crossword creator that learns what its readers can solve

**Result.** On 12 days it had never seen, the trained creator got readers to 5 or 6 words in **52% of games, against 34%** for the untrained one. It did better on all 12 days. I published the test plan before running it.

| Unseen test days | Untrained | Trained |
|---|---|---|
| On target | 34% | 52% |
| Average miss | 1.25 words | 0.79 words |
| Forecast error | 1.56 words | 1.24 words |

| Training round | Scores* | Forecast |
|---|---|---|
| 1 · Nov 10 | 5, 3, 2 | 3.4, 3.8, 4.0 |
| 2 · Nov 25 | 4, 6, 3 | 3.5, 4.0, 4.1 |
| 3 · Nov 26 | 4, 6, 8 | 4.7, 4.6, 5.2 |
| 4 · Nov 27 | 7, 8, 6 | 5.0, 5.0, 5.2 |
| 5 · Nov 28 | 6, 4, 6 | 5.2, 5.3, 5.5 |

\*Words solved by the sports, entertainment and current affairs fan. The test covers 432 games each and three separate trainings.

## How it learns

Every attempt by a reader is evidence: this reader, this kind of clue, solved or not. After each round the creator updates a small statistical model of what makes a clue solvable. It uses that to work out each reader's chance of finishing on 5 or 6, and picks the eight clues that raise it most.

It starts knowing nothing. By round five it had worked out that well-known answers, a reader's own subject and answers in headlines all make clues easier, and had learned how far to trust its own test solver.

## Key choices

- **Readers solve from memory.** They read the news, note what a person would still remember that evening, then lose the paper. They fill in the word they are surest of first, and they do give up.
- **Every clue is test-solved blind.** A model tries each clue without the answer, as real crossword editors do. In development, readers got 87% of the clues it always solved and 11% of those it never solved.
- **Statistics do the learning, not a language model.** Five rounds give about 120 attempts: enough for six numbers, far too few for fine-tuning. I can read and explain every change it makes.
- **Different models write, review and play:** DeepSeek V4.1 Flash, GLM 4.7 and Nemotron 3.5 Super.

## What I rejected

- **My own first version.** Readers had the news open, so they solved exactly the clues they could look up. It hit the target in 9 of 9 final games, but there was nothing real to learn.
- **Letting the creator rewrite its own instructions.** It wrote sensible-looking notes after each round. In my first test they did not help: 55% of games on target without them, 46% with them. I removed them and ran a second test on new days.

## Did it really improve?

Yes. Learning cut the average miss from the target by **0.45 words** (95% range 0.30 to 0.62), and each of the three trainings helped. But about half of all games still miss, because five rounds is little evidence and single games are noisy. Its forecasts also looked better, but this test does not prove that.

**The three puzzles I am sending did worse: 3 of 9 games on target.** Readers solved 5, 7, 6 (Dec 18), then 1, 2, 2 (Oct 28), then 4, 2, 5 (Dec 31). In the 12-day test, three puzzles from this creator would do that badly about one time in ten. I kept them because I had published the rule that I would: picking puzzles by their scores would make the result meaningless.

## Where the player is unlike a real person

- All three readers are one model with the same general knowledge. Only their reading and patience differ.
- It sometimes misspells or blanks on an answer anyone would know, and it gets one try per word.
- It has no taste. It cannot say whether a puzzle was fun, so the creator never learns that.

## What I would do next

Learn from people. A few real solvers would show which clues are fun as well as fair. That is the biggest gap: some clues still ask for obscure names from the news.
