# Test plan, written before the official run

I wrote this plan before running the official experiment, so the result cannot shape the question. The commit date shows when.

## The question

Does the creator make better puzzles because it learned from play? A good puzzle lets each of the three readers solve 5 or 6 of its 8 words.

## The days

| Use | News from | Why |
|---|---|---|
| Building and tuning | December 14–17, 20–24, 27, 28 and 30 | Seen many times while designing, so never used for official results |
| Training | December 6–10 | Five rounds. This creator writes the puzzles I submit. |
| Two repeat trainings | December 1–4 and 11, then November 29 and December 13, 25, 26 and 29 | One training can be lucky. Three show what the method does. |
| Test, 12 days | November 11–16, 18–20 and 22–24 | New to every creator. Nobody learns from them. |
| Final three puzzles | December 31, January 1 and January 2 | Had not been published when this plan was written |

The news feeds carried too few full stories on November 17, 21 and 30 and December 5 and 12.

## What is compared

Each test day, the same three readers play 12 puzzles from an untrained creator and 12 from trained ones, four from each training. That is 432 games on each side. A third version, with 216 games, has the learned model of its readers but not its writing notes. It shows what the notes add.

## How success is judged

1. **Main measure: how far scores miss the 5–6 target.** Solving 3 is a miss of 2, and so is solving 8. The trained creators should miss by less than the untrained one on the same days.
2. **Second measure: how well the creator predicts its readers' scores.** This shows whether it understands them, even when a game is decided by luck.

For both I report the average difference with a 95% range, found by resampling whole days. If the range includes zero, I will say that improvement is not proven.

## What I expect

I replayed the training several hundred times in a simulator fitted to my development games. The untrained creator missed by about 0.6 words and the trained one by about 0.5. A creator with perfect knowledge of its readers would still miss by about 0.45, because some luck never goes away. So I expect a real but modest gain, about 0.1 words, and I may not be able to prove it with this many games.

## Rules

- Nothing changes after training starts: no code, prompts, settings or models.
- Every test day counts. No day or puzzle is dropped or rerun because of its score.
- The three final puzzles are the first valid ones the trained creator makes, whatever their scores.
- A failed connection may be retried. A finished puzzle may not.
