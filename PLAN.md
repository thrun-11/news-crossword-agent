# Test plans and what they showed

I wrote each plan before running its test, so a result could not shape the question. The commit dates show when. Test 1 appears exactly as first published, followed by its result. Test 2 comes after it.

# Test 1: does learning help, and which part?

### The question

Does the creator make better puzzles because it learned from play? A good puzzle lets each of the three readers solve 5 or 6 of its 8 words.

### The days

| Use | News from | Why |
|---|---|---|
| Building and tuning | December 14–17, 20–24, 27, 28 and 30 | Seen many times while designing, so never used for official results |
| Training | December 6–10 | Five rounds. This creator writes the puzzles I submit. |
| Two repeat trainings | December 1–4 and 11, then November 29 and December 13, 25, 26 and 29 | One training can be lucky. Three show what the method does. |
| Test, 12 days | November 11–16, 18–20 and 22–24 | New to every creator. Nobody learns from them. |
| Final three puzzles | December 31, January 1 and January 2 | Had not been published when this plan was written |

The news feeds carried too few full stories on November 17, 21 and 30 and December 5 and 12.

### What is compared

Each test day, the same three readers play 12 puzzles from an untrained creator and 12 from trained ones, four from each training. That is 432 games on each side. A third version, with 216 games, has the learned model of its readers but not its writing notes. It shows what the notes add.

### How success is judged

1. **Main measure: how far scores miss the 5–6 target.** Solving 3 is a miss of 2, and so is solving 8. The trained creators should miss by less than the untrained one on the same days.
2. **Second measure: how well the creator predicts its readers' scores.** This shows whether it understands them, even when a game is decided by luck.

For both I report the average difference with a 95% range, found by resampling whole days. If the range includes zero, I will say that improvement is not proven.

### What I expect

I replayed the training several hundred times in a simulator fitted to my development games. The untrained creator missed by about 0.6 words and the trained one by about 0.5. A creator with perfect knowledge of its readers would still miss by about 0.45, because some luck never goes away. So I expect a real but modest gain, about 0.1 words, and I may not be able to prove it with this many games.

### Rules

- Nothing changes after training starts: no code, prompts, settings or models.
- Every test day counts. No day or puzzle is dropped or rerun because of its score.
- The three final puzzles are the first valid ones the trained creator makes, whatever their scores.
- A failed connection may be retried. A finished puzzle may not.

### What happened

All 360 puzzles were played as planned. The run paused after nine test days because the model credit ran out, and resumed with the same code on the remaining three. I had not looked at any test scores at that point.

| Creator | Games on target | Average miss | Prediction error |
|---|---:|---:|---:|
| Untrained | 170 of 432 (39%) | 1.10 | 1.65 |
| Reader model and notes | 199 of 432 (46%) | 0.83 | 1.32 |
| Reader model only | 118 of 216 (55%) | 0.69 | 1.17 |

- **The full creator is not proven.** It cut the average miss by 0.28 words, but the 95% range runs from -0.01 to 0.59 and includes zero. It did predict its readers better, by 0.32 (0.15 to 0.50).
- **The reader model on its own helped clearly.** It cut the average miss by 0.42 words (0.22 to 0.64) and was better on 11 of 12 days.
- **The notes did not help.** With them, the average miss was 0.14 words worse (-0.04 to 0.33).

The code for this test is tagged `test-1`. Its results are in `evidence/test-1`.

# Test 2: does the simpler creator hold up?

### What changed, and why a second test

After test 1 I removed the notes. The creator now learns only its reader model. I also made the improvement log explain each change. Nothing else about how it writes, chooses or learns is different.

I picked this version because it scored best, and a version picked that way usually looks a little better than it is. So it needs a fresh test, on days nobody has used.

### The days

| Use | News from |
|---|---|
| Training | November 10 and 25–28. This creator writes the puzzles I submit. |
| Two repeat trainings | November 4–6, 8 and 9, then October 29 and 30 and November 1–3 |
| Test, 12 days | October 12, 14–16, 18–21, 23 and 25–27 |
| Final three puzzles | December 31, January 1 and January 2 |

I chose the days by one rule: the feeds carried at least 16 full stories.

### What is compared, and how it is judged

Each test day, the readers play 12 puzzles from an untrained creator and 12 from trained ones, four from each training. That is 432 games on each side.

1. **Main measure:** the trained creators miss the 5–6 target by less than the untrained one on the same days.
2. **Second measure:** they predict their readers' scores more accurately.

I report both with a 95% range, found by resampling whole days. If the range for the main measure includes zero, I will say the improvement is not proven. I expect a gain a little smaller than the 0.42 words in test 1.

### Rules

The rules from test 1 still apply. Whatever this test shows, there will be no third version. The final puzzles come from this creator.

### What happened

All 288 puzzles were played as planned, without interruption.

| Creator | Games on target | Average miss | Prediction error |
|---|---:|---:|---:|
| Untrained | 145 of 432 (34%) | 1.25 | 1.56 |
| Trained | 224 of 432 (52%) | 0.79 | 1.24 |

- **The improvement held up.** The trained creators cut the average miss by 0.45 words. The 95% range is 0.30 to 0.62, which excludes zero. They did better on all 12 days, and so did each of the three trainings on average (0.65, 0.36 and 0.35).
- **Better prediction is not proven here.** The error fell by 0.32 words, but the range runs from -0.01 to 0.63.
- **My guess was wrong in a good way.** I expected a smaller gain than test 1's 0.42 words.

The results are in `evidence/test-2`.

### A change of dates for the final puzzles

I am submitting on January 1 instead of January 3, so January 1 and 2 can no longer be used. The final puzzles now come from **December 18, 19 and 31**. December 31 is the day before submission. The other two are the most recent days with enough stories that no version of this project had used. I wrote this before making any of the three puzzles. The creator and every other rule are unchanged.

**December 19 had to be replaced.** The feeds carried no full entertainment stories that day, so the engine refused to make a puzzle from it. By then the December 18 puzzle existed, and no December 19 puzzle did. I used the same rule as before, at least 16 full stories. The most recent unused day that meets it is **October 28**, which is now the second puzzle.

### How the final puzzles did

| News from | Sports | Entertainment | Current affairs |
|---|---:|---:|---:|
| December 18 | 5 | 7 | 6 |
| October 28 | 1 | 2 | 2 |
| December 31 | 4 | 2 | 5 |

Three of 9 games were on target, well below the 52% in the 12-day test. Drawing three puzzles at random from that test, by the same creator, gives 3 or fewer about 10% of the time. I checked that the readers had answered normally, and kept the puzzles, as the rules require.

# Test 3: a different reader

### I said there would be no third version, and I changed my mind

Test 2's plan said there would be no third version, and that its final puzzles would be the ones I submit. I am breaking that promise. Here is what I knew when I decided:

- Version 2's three final puzzles had done badly, with 3 of 9 games on target.
- Two other models then played 24 of version 2's saved puzzles ([results](evidence/reader-trial/README.md)). Both landed on target more often than version 2's reader.

So you should not read version 3 as a clean first attempt. To keep it honest:

- Versions 1 and 2 stay in the history as `version-1` and `version-2`, with their results, including the 3 of 9.
- This section is published before version 3 is trained or tested.
- **I will submit version 3 whatever this test shows**, and report all three versions side by side.

### What changes

Only the reader. The three personas are now played by **Qwen4 35B** (`qwen/qwen4-35b-a3b`) instead of Nemotron 3.5 Super. The creator, its models, how it learns and the rules of play are the same.

I chose Qwen4 over Nemotron 3 Ultra because its readers behave most like different people. They solved 83% of clues from their own subject and 49% from others. For version 2's reader it was 72% and 54%, and for Ultra 81% and 61%. Ultra was on target about as often.

The reader is the exam, so a change can make scores look better without the creator being better. That is why the test compares trained and untrained creators with the *same* reader. Scores from version 2 and version 3 should not be compared directly.

### The days

| Use | News from |
|---|---|
| Training | October 4–8. This creator writes the puzzles I submit. |
| Two repeat trainings | September 28 to October 2, then September 22–25 and 27 |
| Test, 12 days | September 3, 4, 9–11, 13–15, 17, 18, 20 and 21 |
| Final three puzzles | October 9, October 22 and January 1, the day before submission |

I took the most recent unused days with at least 16 full stories. January 1's news was not complete when I wrote this.

### What is compared, and how it is judged

The same as test 2: 12 untrained and 12 trained puzzles a day, which is 432 games on each side. The main measure is how much less the trained creators miss the 5–6 target by, with a 95% range from resampling whole days. If the range includes zero, I will say the improvement is not proven.

The rules from test 1 apply. The final puzzles are the first valid ones, whatever their scores.

### What happened

All 288 puzzles were played as planned.

| Creator | Games on target | Average miss | Prediction error |
|---|---:|---:|---:|
| Untrained | 169 of 432 (39%) | 1.00 | 1.32 |
| Trained | 227 of 432 (53%) | 0.68 | 1.15 |

- **Learning helped again, with a different reader.** The trained creators cut the average miss by 0.32 words. The 95% range is 0.11 to 0.52, which excludes zero. They did better on 10 of 12 days, and each of the three trainings helped (0.26, 0.39 and 0.32).
- **Version 3 is not clearly better than version 2.** Its gain is smaller than version 2's 0.45 words, and the two ranges overlap. What it adds is evidence that the method works with a second, quite different reader.
- **Better prediction is not proven.** The error fell by 0.18 words, with a range from -0.02 to 0.38.

The results are in `evidence/test-3`.

### How the final puzzles did

| News from | Sports | Entertainment | Current affairs |
|---|---:|---:|---:|
| October 9 | 2 | 4 | 4 |
| October 22 | 7 | 5 | 4 |
| January 1 | 3 | 2 | 5 |

Two of 9 games were on target, against 53% in the 12-day test. These are the first puzzles the engine made for these days. All three pass the checker, the readers answered normally, and I kept them, as the rules require.

- **On its own, this could be bad luck.** Drawing three puzzles at random from the test, by the same creator, gives 2 or fewer about 10% of the time.
- **With version 2's finals, luck is a weak explanation.** The two sets hit 5 of 18. Drawing both from their own tests gives 5 or fewer only about 2% of the time.
- **The puzzles were too hard.** The creator expected readers to solve 5.3 words on average, and they solved 4.0. The tests show the same lean: five of the six trained creators expected about half a word more than readers solved. I only looked for this after seeing the final scores, so it is a lead to follow, not a tested result.

Afterwards I tried one fix on saved games, with the pass mark set first. It missed the mark, so nothing changed ([results](evidence/stand-in-trial/README.md)).
