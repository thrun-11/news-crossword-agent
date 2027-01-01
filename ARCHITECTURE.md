# How it works

Two agents. The **creator** turns one day of news into a crossword. The **player** solves it as three different readers. After each round the creator studies the games, updates what it believes makes a clue easy or hard, and uses that to choose the next puzzle.

```mermaid
flowchart LR
    N["One day of news"] --> D["Draft clues<br/>three wordings each"]
    D --> R["Review<br/>true, tasteful, fun?"]
    R --> T["Blind trials<br/>can a test solver get it?"]
    T --> C["Choose eight clues<br/>that should land on 5 or 6"]
    B["Reader model<br/>what makes a clue solvable"] --> C
    C --> P["Proofread"]
    P --> G["Three readers play"]
    G --> L["Learn from every attempt"]
    L --> B
```

## The creator

| Step | What happens | Where |
|---|---|---|
| Collect | Up to six full stories per subject, from two dated public feeds. A feed that stays down stops the run, so a partial day never passes as a full one. | `news.py` |
| Draft | Three answers per story. Each gets an easy, a medium and a hard clue, plus a guess at how widely known the answer is. | `creator.py` |
| Check | Code confirms that each answer appears in its story and that the clue does not give it away. Stories about death, violence and crime are dropped. | `creator.py` |
| Review | A different model removes clues that are untrue, unfair or in poor taste, and rates how much fun they are. If a subject is left with too few stories, the creator drafts more. | `creator.py` |
| Blind trials | A test solver tries every clue without seeing the answer: twice with no news at all, and twice knowing only the headlines. | `creator.py` |
| Choose | A search tries hundreds of ways to fit eight words into the grid. For each, it picks the wordings that give all three readers the best chance of solving 5 or 6. | `grid.py`, `creator.py` |
| Proofread | One last look at the eight chosen clues. Any that fail are swapped out. | `creator.py` |

## The player

Each reader is a fresh session with no memory of earlier puzzles. The player never changes.

1. **Read the news.** A reader gets full stories on their own subject and only headlines for the rest.
2. **Put it away.** They write down what a normal person would still remember that evening: up to three short facts per full story, and a loose gist of some headlines. Code enforces the length. The news itself is then gone.
3. **Solve from memory.** They look over every open clue, fill in the word they are surest of, and look again when a right answer adds crossing letters. After a wrong guess nothing new is on the page, so they move to their next idea.
4. **Give up** after 3, 4 or 6 misses in a row, as the brief sets out. A blank counts as a miss.

The referee in `referee.py` is plain Python. It alone compares guesses with answers, and the player never sees what the creator knows.

## How the creator learns

Every attempt is one piece of evidence: this reader, this kind of clue, solved or not. Clues a reader never reached are left out, because they say nothing about difficulty.

The creator fits a small **Bayesian logistic regression** (`learner.py`) to that evidence. It has six inputs:

1. A starting level for any clue
2. Whether the story is from the reader's own subject
3. Whether the answer appears in a headline
4. How well known the answer is
5. How often the test solver got it with no news
6. How often the test solver got it from the headlines

It starts with no knowledge, so every clue looks like a coin flip. It stays cautious when evidence is thin, and older rounds count for 30% less each time.

From those chances it works out how likely each reader is to finish on 5 or 6, including the risk that they give up early. It then picks the puzzle where that likelihood is highest. As its beliefs firm up, it swaps toss-ups for clues readers will probably get, plus one or two they probably won't.

The improvement log records, for each round, what the creator planned, what each reader scored, how far off its forecast was, and which beliefs changed.

## Why these choices

| Decision | Why |
|---|---|
| Readers solve from memory | In my first version they had the news open and solved exactly the clues they could look up. Every score was 5, 5, 6. Nothing about the clues mattered, so there was nothing worth learning. |
| Learn difficulty with statistics, not a language model | Five rounds give about 120 attempts. That is enough for six numbers and far too little for fine-tuning. The result can be read, tested and explained. |
| Blind trials | They predict solving better than any other signal I tried. While building version 2, readers solved 87% of clues the test solver always got, and 11% of those it never got. |
| Two trials, not one | Clues chosen for one lucky success turned out harder than they looked. A second trial removed most of that error. A third added little. |
| No self-written notes | I also let the creator rewrite its own clue-writing instructions after each round. A test on 12 unseen days showed no benefit, so I removed them. The code for that version is tagged `test-1`, and [PLAN.md](PLAN.md) has the numbers. |
| Qwen4 as the readers | In a side trial its three readers differed most from each other: 83% of clues solved in their own subject, 49% elsewhere. See [the trial](evidence/reader-trial/README.md). |
| Three model families | The writer, the reviewer and the player are different models. A model that marks or solves its own clues tends to share its own mistakes. |

## Models

| Job | Model | Served by |
|---|---|---|
| Write, test-solve and proofread clues | `deepseek/deepseek-v4.1-flash-1214` | Vercel AI Gateway |
| Review clues | `zai/glm-4.7` | Vercel AI Gateway |
| Play as the three readers | `qwen/qwen4-35b-a3b` | NVIDIA |

All calls go through one adapter, `llm.py`. It retries temporary failures, never switches models, and saves each accepted answer so an interrupted run can resume. Calls to NVIDIA are spaced out, because its free service stalls beyond about 40 a minute.

## Known limits

- **The readers are one model with three reading habits.** They share the same general knowledge, and all three can fail a clue for the same odd reason.
- **They sometimes misspell or blank on an easy answer** that a person would get.
- **The test solver is the same model that writes the clues**, in a fresh session without the answers. It may find that model's style easier than a stranger would.
- **Code cannot tell whether a clue is fair or enjoyable.** The reviewer and proofreader are models, and some weak clues get past them. Obscure names from the news are the most common problem.
- **Two trainings on different days can leave the creator with different beliefs,** which is why I repeat the training three times.
- **Trained creators are too hopeful.** In tests 2 and 3, five of the six expected about half a word more than readers then solved, so their puzzles ran hard. Picking the puzzle with the best forecast tends to pick one whose forecast is too high. The final puzzles showed it most: 5.3 words expected, 4.0 solved.
- **More of the same would not help much.** On version 3's saved games, five rounds gave about three quarters of the forecasting gain that 120 rounds gave. Adding a second test solver from another company barely changed it. Rehearsing each clue with [a stand-in for each reader](evidence/stand-in-trial/README.md) helped the forecasts slightly, but not the puzzles.
