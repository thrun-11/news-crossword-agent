# News crosswords that learn from their readers

One agent writes a 9×9 crossword from a day of real news. Another plays it as a sports fan, an entertainment fan and a current affairs fan, who read the news in the morning and solve from memory at night. After each round the creator studies their games and changes what it writes next. A good puzzle lets every reader solve 5 or 6 of its 8 words.

**Does it learn?** Yes. In a test on 12 days it had never seen, the trained creator landed on target in 53% of games, against 39% for the untrained one. An earlier test with a different set of readers showed the same thing. The three final puzzles did much worse, with 2 of 9 games on target, and the [report](REPORT.pdf) says what I make of that.

There are three versions, and this is the third. Each earlier one is kept under its tag.

| | Version 1 | Version 2 | Version 3, submitted |
|---|---|---|---|
| Readers | Had the news open | Solve from memory (Nemotron 3.5 Super) | Solve from memory (Qwen4 35B) |
| The creator learns | How many clues to take from each subject | What makes a clue solvable | The same as version 2 |
| On target, untrained and trained | 2 of 9 and 9 of 9 | 34% and 52% | 39% and 53% |
| Final puzzles on target | 9 of 9 | 3 of 9 | 2 of 9 |
| Why I moved on | Readers could look everything up, so the scores meant nothing | Its final puzzles did badly, and its readers behaved too much alike | |
| Code | [`version-1`](https://github.com/thrun-11/news-crossword-agent/tree/version-1) | [`version-2`](https://github.com/thrun-11/news-crossword-agent/tree/version-2) | `main` |

Versions 2 and 3 have different readers, so compare trained with untrained rather than one version with another.

| Start here | |
|---|---|
| [REPORT.pdf](REPORT.pdf) | One page: choices, results and limits |
| [submission/](submission) | The three final puzzles and the [improvement log](submission/improvement.md) |
| [crossword.html](crossword.html) | Download and open it to play the puzzles and see what was learned |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How each part works, and why |
| [PLAN.md](PLAN.md) | The three tests, with plans published before they ran, including why I broke my own rule to make version 3 |

## Set up

You need Python 3.12.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -t .
python3 check_puzzle.py submission/final-*.json
```

The tests need no keys and no network.

## Run it

Live runs need two keys: one for the [Vercel AI Gateway](https://vercel.com/docs/ai-gateway), which serves the creator's models, and one for [NVIDIA](https://build.nvidia.com), which serves the readers.

```sh
export VERCEL_API_KEY=your-key
export NVIDIA_API_KEY=your-key
```

**All five training rounds, one command:**

```sh
python3 -m crossword train
```

It takes about 6 minutes and costs roughly 20 cents. After each round it prints what the creator planned, how each reader did and what it changed.

**The three final puzzles, with the creator frozen:**

```sh
python3 -m crossword final
python3 check_puzzle.py runs/final/final-*.json
```

**One puzzle for any date**, before and after training:

```sh
python3 -m crossword try --date 2026-12-14
python3 -m crossword try --date 2026-12-14 --trained
```

**A page to play the puzzles and see what was learned:**

```sh
python3 -m crossword show
```

**The full test from PLAN.md** repeats the training twice more and plays 288 puzzles. It takes about 2 hours:

```sh
python3 -m crossword compare
```

If anything is interrupted, run the same command again. It picks up where it left off. A new run gives different puzzles, because the models answer differently each time.

## What a run writes

| File | Contents |
|---|---|
| `runs/train/improvement.md` | The improvement log, in plain words |
| `runs/train/improvement.jsonl` | The same log as data, one line per round |
| `runs/train/creator.json` | Everything the creator knows after round five |
| `runs/final/final-{1,2,3}.json` | The finished puzzles, with every guess |
| `runs/crossword.html` | The page to play and explore |

## The code

| File | Job |
|---|---|
| `news.py` | Collects a day of full stories from News On AIR and The Statesman |
| `creator.py` | Drafts, checks, reviews, test-solves, chooses and proofreads clues |
| `grid.py` | Finds ways to fit eight connected words into the grid |
| `learner.py` | What the creator believes about its readers, learned from their games |
| `player.py` | The three readers |
| `referee.py` | Runs each game and keeps the score |
| `runner.py` | Training, final puzzles, the test and the logs |
| `llm.py` | The one connection to the models |
| `show.py` | Builds the web page |

## Your own dates or news

Copy `plan.toml`, change the dates and pass it with `--plan`. Use a new `--out` folder for each experiment. To use your own articles, pass `--news-dir` with one `YYYY-MM-DD.jsonl` file per day. Each line needs `title`, `url`, `published_at` with a time zone, `topic` (`sports`, `entertainment` or `current_affairs`) and a full-text `body`.
