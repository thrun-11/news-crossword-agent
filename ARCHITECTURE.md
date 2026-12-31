# A news crossword engine that learns

**Python 3.12 · DeepSeek V4.1 Flash writes · GLM 4.7 plays · A deterministic referee**

The creator learns which mix of news clues gives **each** of three readers a fair chance to solve **5 or 6 of 8 words**. The player stays fixed. Python owns the grid, game rules, scoring and learning rule. A language model proposes clues and guesses in separate sessions.

The engine runs a development sequence or a five-round training experiment followed by three unseen dates. See [README.md](README.md) for runnable commands and cache locations.

## One round

```mermaid
flowchart TD
    N["One day's verified articles"] --> C["Creator · propose and verify clues"]
    Q["Creator policy · desired clue counts"] --> G["Place eight words by backtracking"]
    C --> G
    G --> K["Private solution and source links"]
    G --> V["Blank grid, clue IDs, lengths and clues"]
    N --> F["Filter the day's reading by persona"]
    V --> P["Fixed player · three isolated games"]
    F --> P
    P -->|One guess| J["Referee"]
    K --> J
    J -->|Continue with accepted guesses or stop| P
    J --> R["Three completed play histories"]
    K --> X["Assemble and validate puzzle JSON"]
    R --> X
    X -->|Training only| U["Update from observed scores and log the change"]
    U -->|Next date| Q
    X -->|Final only| O["Save the scored puzzle with policy frozen"]
```

The referee is ordinary Python code. It alone compares guesses with the private solution during play. Every persona gets the same puzzle and a different view of the same news collection. Only the creator carries learned state into the next day.

## Interfaces and ownership

| Python module | Contract | Responsibility |
|---|---|---|
| `news.py` | `collect(day, cache) -> list[Article]` | Find, date-check, classify and deduplicate complete articles. |
| `creator.py` | `propose(articles, client)` and `edit_clues(...)` | Produce answer, clue, source ID, supporting passage and difficulty category. |
| `grid.py` | `build(candidates, mix, seed) -> Solution` | Select and place words jointly, number entries and verify the finished grid. |
| `player.py` | `board_view(words)` and `reading(articles, persona)` | Construct fresh, allowlisted player inputs. |
| `player.py` | `forecast(...)`, `pick(...) -> Attempt` | Pick one untried clue and submit one guess or a blank. |
| `referee.py` | `play(words, articles, persona, client)` | Own progress, accepted crossings, streaks and termination. |
| `policy.py` | `decide(requested, actual, scores)` | Compute the next mix, predicted effect and reason from play. |
| `runner.py` | `train(plan, out)`, `evaluate(plan, out)` | Control dates, checkpoints, validation, logs and exports. |

Use Pydantic models in `models.py` with extra fields forbidden. Keep model calls behind one adapter in `llm.py` with a scripted test double. Use local JSON files for the eight dates. A database, agent framework and web server would add setup without helping the evaluation.

## 1. Build one trustworthy news collection per day

1. Read dated public WordPress posts from [News On AIR](https://newsonair.gov.in/) and [The Statesman](https://www.thestatesman.com/), or use a local date-indexed JSONL archive. Clean the HTML of each full article and reject obvious truncations and protected posts. The English topic mapping uses publisher sections and category IDs.
2. Record `title, url, published_at, topic, body`. Check the publisher's original publication time, ignoring crawl and modification times. Default to **Asia/Kolkata** for the calendar day. Keep the original timestamp and offset for audit. Reject wrong dates, incomplete text, protected posts and duplicate stories.
3. Select up to six complete stories per topic and assign local IDs. Select articles before choosing answers. Send all eligible headlines to the players in a stable order independent of grid numbering. This avoids revealing exactly which eight stories were used.
4. Keep raw text private, outside version control. Retain only material permitted for the intended processing and replay. Keep credentials in environment variables. Treat all article text as data and disable tools in model calls.

**First live feasibility test** — On a development date outside the eight run dates, verify that all three topics have accessible bodies, correct dates and enough intersecting words. If discovery fails, use the same interface with another feed or authorized archive. Never invent sources, substitute snippets for articles or silently borrow from another day. Retry a slow feed. If it stays down, stop without saving, because a partial day would silently skew the puzzle.

## 2. Create a puzzle

### Clues and evidence

Generate several candidates per article in structured batches. The official run had 34 to 47 usable candidates per day. Each carries a source ID and a short supporting text span. Python copies the title, URL and publication date from the source record. The model cannot invent those fields.

- **Headline clue** — the answer and the fact needed to solve it are recoverable from a headline.
- **Specialist clue** — the relevant detail appears in the article body and is absent from the day's headline collection. Label it sports, entertainment or current affairs according to its source. Use `other` only for headline clues.

Require an answer supported by the recorded text and normalized to 3–9 uppercase ASCII letters. Check that the evidence occurs in the article. Reject answer leakage after removing punctuation and lowercasing the clue, matching the supplied checker. Reject any candidate whose clue, headline or evidence mentions death, violence or crime. Apply the same filter to edited clues. These checks cover the answer, its source and the subject matter. They do not cover the clue's wording. The prompts ask the model to avoid vague clues and to correct unsupported facts, but no code verifies that a clue is accurate, fair or has only one possible answer.

### Grid search

Use a 9×9 array and an index from each letter to candidate word positions. Try several seed words and placements near the middle. For each subsequent word, align a matching letter perpendicular to an existing entry. Backtrack over **both** word choices and positions.

1. Reject out-of-bounds cells, conflicts, same-direction overlaps, occupied end caps, accidental side contacts, repeated answers and reused stories.
2. Require a crossing on every placement after the first. Track remaining clue counts and prune branches that cannot fill them.
3. At eight entries, independently rescan rows and columns for every run of at least two letters. Require exactly the eight intended runs, each at least three letters, and one connected component. Number starts in row-major order from 1. A shared start gets the same number for both directions. Export 1-based coordinates.
4. Prefer layouts closest to the requested mix, then a wider spread of topics, then more crossings. Break ties deterministically. Record requested and actual counts.

Replenish sparse specialist categories from the same articles before layout. Bound the grid search by visited nodes and try alternate seeds and placements. When the exact mix fails, rank the valid alternatives found by distance to the requested mix. If no valid grid exists, stop before play. Edit the selected clues against their headlines or full text. Lock the puzzle before scoring.

## 3. Play without exposing the solution

| Persona | Complete articles | All remaining topics | Consecutive misses to stop |
|---|---|---|---:|
| `sports_fan` | Cricket, football and other sports | Headlines | 3 |
| `entertainment_fan` | Films, music and celebrities | Headlines | 4 |
| `current_affairs_fan` | Politics, business and technology | Headlines | 6 |

Construct the player request from scratch using only the persona, reading, clue text, IDs, coordinates, directions and lengths. These describe the blank grid. Natural occurrences in articles are allowed. Keep the filled grid, creator's candidate pool, clue-to-source mapping, difficulty labels, target scores, creator settings and all other games private.

Inside the player, rank the sentences and headlines available to this reader by how many distinctive terms they share with a clue. Give rarer terms more weight using inverse document frequency. List up to eight matching-length words from those sentences, excluding stop words and terms in the clue. The model can choose one of them, supply another guess, or abstain. This reduces misspellings and length errors. The retrieval step sees exactly the same filtered text as the player and has no access to the solution.

Make a fresh request for each persona and puzzle. Each request returns a ranked list of eight proposed guesses with fields `word` and `guess`. This reduces up to 24 player requests to three. Python picks a single untried guess at a time, applying length and crossing constraints using the reader’s own correct guesses. Once candidates run out, the player submits blanks. Only attempts made before the stopping condition enter the history. The model does not generate a second guess after seeing a new crossing.

- Normalize case and whitespace before scoring and recording. A wrong guess or `""` increments the streak. A correct guess resets it to zero and fills the player's own letters.
- Stop immediately at the persona limit, including on the last word. Otherwise stop after every word has been attempted. Count distinct correct IDs. Never record unattempted clues as misses.
- A malformed response, timeout or provider failure is an execution error. Retry up to four times, increasing the output allowance on truncation. Completed responses remain cached if the run stops. Never retry a valid wrong guess.

**Limitations** — The model brings prior knowledge, can infer specialist facts from clues and may remember more text than a human. One try per word also removes a human solver's ability to revisit a tricky clue. Report these effects in the write-up.

## 4. Learn from five rounds with three personas each

The learned state is a four-integer target mix `q = (H, S, E, C)`. The counts sum to eight. Start at **(2, 2, 2, 2)**, an even split that assumes nothing about the readers. An earlier version started at (4, 1, 1, 2). That mix already gives the readers 5, 5 and 6 accessible clues, so it had the answer built in and left the creator nothing to learn.

After all three games pass validation, compute their actual scores from the attempts. Evaluate holding the current mix or moving **one** slot between categories. A headline slot is accessible to every reader. A specialist slot is primarily accessible to its own reader. Use that approximation to predict which small change will help.

If the grid needed a fallback mix, log the actual scores and discrepancy, and retain the requested policy for the next day. A shortage of words that fit the grid is poor evidence about the difficulty of the requested mix. Count such rounds explicitly when assessing how much opportunity the creator had to learn.

```text
gap(s)             = max(5 - s, 0, s - 6)
access(q, p)       = q.H + q.specialty[p]
forecast(p, next)  = clamp(score[p] + access(next, p) - access(q, p), 0, 8)

If realized mix differs from q, return q and record the fallback.
For each feasible one-slot move and the unchanged mix
    compute each persona's gap from its forecast
    rank by (largest gap, sum of gaps, slots moved, specialty count spread, mix)
Choose the lowest rank and save it for the next round.
```

Feasible counts are nonnegative and sum to eight. Spread is the largest specialist count minus the smallest. The first ranking term protects the worst-served reader. The third favors holding when a change offers no gain. The one-slot limit reduces overreaction to one unusual news day. Forecasts only guide the next puzzle. They never set a player's answers or reported score.

**Worked example with hypothetical scores, starting from (4, 1, 1, 2)**

| Persona | Actual score | Accessible slots before | Accessible slots after | Forecast |
|---|---:|---:|---:|---:|
| Sports | 4 | 5 | 6 | 5 |
| Entertainment | 6 | 5 | 5 | 6 |
| Current affairs | 7 | 6 | 5 | 6 |

The next mix becomes **(4, 2, 1, 1)**. One current affairs detail moves to sports. If the observed scores were **(5, 6, 5)** instead, the same rule would keep the original mix. The next day's games determine whether the change worked. Early exits, difficult wording and crossing letters can all break the forecast.

Write one `improvement.jsonl` entry per completed training round with the date, round, scores by persona, final streaks, give-ups, per-person gaps, requested and realized mix, next mix and a plain-language reason. Save the update after round five as the final policy. Never tune the player, model or prompts between rounds.

## 5. Run and evaluate

Run these commands with `VERCEL_API_KEY` set or add `--key-file` to the two engine commands. The experiment manifest pins the policy file automatically.

```bash
python3 -m crossword train --plan run.example.toml
python3 -m crossword final --plan run.example.toml
python3 check_puzzle.py runs/final/final-1.json runs/final/final-2.json runs/final/final-3.json
```

- Declare five distinct training dates and three distinct final dates in advance. Reject overlap with each other or development data. Require the day before the actual submission date in the final set. Recheck if submission moves. Keep final news out of discovery, prompts, caches and tuning until the policy is frozen.
- Run the five training rounds sequentially with one command. Store the seed, model and prompt versions, plan, input references, raw attempts and policy per round. Commit round state atomically and derive the log from committed rounds. Resuming a failed run must never apply the same update twice.
- Freeze the policy and all other settings. Run all three final days independently with that same snapshot. Save the first valid completed run per day, including unfavorable scores. No updates or score-based replacements.
- Report **target hits out of 9** across final persona–day pairs, **mean gap**, worst gap and give-ups. Also show the full scores by day. A mean score of 5.5 alone can conceal serious misses.
- To test whether learning helped, seal the final outputs first. Then run the initial policy separately on those same three days with the same candidate pools, player and grid seeds. Keep comparison files outside the submission directory. Compare paired gaps and target hits, report ties or regressions, and leave final files untouched. Three days provide limited evidence.

## 6. Validation and delivery

Use [the sample](sample_puzzle.json) as a format fixture and [the original checker](check_puzzle.py) as an independent acceptance test. The sample news is fictional. The checker accepts empty histories with zero scores and arbitrary nonempty IDs. Enforce the stronger rules below inside the engine.

| Test | Required result |
|---|---|
| Grid round trip | Reconstructed entries exactly match the solution. Catch stray two-letter runs, disconnected islands, bad numbers and conflicting crossings. |
| Input isolation | Capture model requests. A marker planted only in a private field or an off-topic body never reaches that player. No previous game survives a new session. |
| Referee replay | The sample reproduces 5, 6 and 5 solves. Only sports gives up. Test blanks, streak resets, threshold on the last turn, empty histories and extra attempts. |
| Feedback | The worked example changes one slot. In-range results and fallback rounds hold. All counts remain nonnegative and sum to eight. Unattempted clues never count as attempted misses. |
| Source integrity | Reject mismatched dates, absent evidence, truncated bodies, and placeholder URLs. Clue wording is not checked by code, so read the final clues against their articles. |
| End to end | One command completes five rounds and writes five decisions. Three unseen dates use an unchanged policy. Each exported JSON passes the checker. |

Export exactly `puzzle_id`, `news_date`, `grid`, `words` and `plays` as in the sample. Match IDs and filenames from `final-1` through `final-3`. Publish the repository with setup and run instructions, the three JSON files, the generated log and a one-page account of decisions, rejected options, measured results and player limitations. Keep credentials and raw articles out of the submission.

## Model choice and cost

| Role | Model | Extended reasoning |
|---|---|---|
| Propose answers and clues | `deepseek/deepseek-v4.1-flash-1214` | Off |
| Polish the eight chosen clues | `deepseek/deepseek-v4.1-flash-1214` | Low |
| Play as all three readers | `zai/glm-4.7` | Off |

Both run through the [Vercel AI Gateway](https://vercel.com/docs/ai-gateway) behind one adapter in `llm.py`. The writer and the players are different models on purpose. When one model does both jobs, it can solve a poor clue simply because it shares the writer's habits.

The first pass proposes word and clue pairs in batches of four articles. A separate pass polishes only the eight selected clues. The players run without extended reasoning, which keeps each request small and the reader fixed.

**How they were chosen.** Candidates played the same three saved development puzzles from December 15 to 17, nine games per run. These are small samples, so the reader scores do not separate the models. Clue writing and reliability did.

| Model | Games on target | Why it was or was not used |
|---|---:|---|
| DeepSeek V4.1 Flash | 14 of 18 | Writer. Built and polished clues for all three days with no rate limits. |
| GLM 4.7 | 8 of 9 | Player. As a clue editor, all four attempts failed: one unusable reply and three over 50 seconds. |
| Beam Contributor | 7 of 9 | Rejected. Limited to five requests a minute. |
| Nemotron 3 Ultra | 8 of 9 | Rejected. The free route allowed 50 requests a day, too few for a full run. |
| Nemotron 3.5 Super | 7 of 9 | Used in the first prototype, for both roles. |
| GLM 5.3 | 3 of 6 | Rejected. Wrote the best clues, but was often rate limited and solved too much as a reader. |

Requests retry on transient failures, and validated responses are saved privately so an interrupted run resumes. There is no fallback to another model. The gateway controls the hosted revision, so saved responses are what make exact replay possible. Scoring and the one-slot policy update run locally. Five rounds supply too little data for useful model fine-tuning.
