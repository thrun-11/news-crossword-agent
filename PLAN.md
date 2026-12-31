# Test plan, written before the official run

I wrote this plan before running the official experiment, so the result cannot shape the question. The commit date shows when.

## The question

Does the creator make better puzzles because it learned from play? A good puzzle lets each of the three readers solve 5 or 6 of its 8 words.

## The days

| Use | News from | Why |
|---|---|---|
| Building and tuning | December 14–17, 20–24, 27, 28 and 30 | Seen many times while designing. Never used for official results. |
| Training, five rounds | December 6–10 | New to the creator |
| Test, 20 days | November 11–16, 18–20, 22–29 and December 1–3 | New to the creator, and never trained on |
| Final three puzzles | December 31, January 1 and January 2 | Had not happened when this plan was written |

November 17, 21 and 30 are left out because the news feeds carried too few full stories.

## What is compared

Four versions of the creator each write a puzzle for every test day. The same three readers play all of them.

1. **Untrained:** knows nothing about the readers.
2. **Reader model only:** knows which clues readers solve, but has no writing notes.
3. **Notes only:** has its own writing notes, but no reader model.
4. **Trained:** has both.

## How success is judged

- **Main measure:** how far scores miss the 5–6 target, averaged over 60 games per version. Solving 3 is a miss of 2. Solving 8 is also a miss of 2.
- **Main test:** the trained creator misses by less than the untrained one on the same days. I report the average difference with a 95% interval, resampling whole days. If the interval includes zero, I will say the improvement is not proven.
- **Also reported:** games on target, and whether each half of the learning helps on its own.

## Rules

- Nothing changes after training starts: no code, prompts, settings or models.
- Every test day counts. No day is dropped or rerun because of its score.
- The three final puzzles are the first valid ones the trained creator makes, whatever their scores.
- A failed connection may be retried. A finished puzzle may not.
