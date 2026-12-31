# News crosswords that learn from their readers

One agent turns a day of news into a 9×9 crossword. Another plays it as a sports fan, an entertainment fan and a current affairs fan. After each round the creator reads how they played and changes its next puzzle, aiming for every reader to solve 5 or 6 of the 8 words.

**Result on three unseen days:** the trained creator hit the target in 9 of 9 games. The untrained one managed 2 of 9 on the same days.

| Start here | |
|---|---|
| [REPORT.pdf](REPORT.pdf) | One page: choices, results and limits |
| [submission/](submission) | The three final puzzles and the improvement log |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How each part works, in detail |
| [evidence/](evidence) | The untrained creator's puzzles, both score summaries and the run record |

## Set up

You need Python 3.12.

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests
python3 check_puzzle.py submission/final-*.json
```

The tests need no key and no network. They cover the full five-round loop, recovery after an interruption, the rules of play and what each reader is allowed to see.

## Run it

Live runs use the [Vercel AI Gateway](https://vercel.com/docs/ai-gateway). Set a key first:

```sh
export VERCEL_API_KEY=your-key
```

Run all five training rounds with one command:

```sh
python3 -m crossword train --plan run.example.toml
```

Then make the three final puzzles, check them, and compare with the untrained creator:

```sh
python3 -m crossword final --plan run.example.toml
python3 check_puzzle.py runs/final/final-*.json
python3 -m crossword baseline --plan run.example.toml
```

The full sequence took about 8 minutes and cost well under $1. If a run is interrupted, repeat the same command and it picks up from saved work.

To try one puzzle on any other date:

```sh
python3 -m crossword dev --date 2026-12-15 --out runs/try
```

A new run will not reproduce the submitted puzzles word for word, because the models answer differently each time. The raw articles and model replies behind the submitted run are not published here, since the articles belong to their publishers.

## What a run writes

| File | Contents |
|---|---|
| `runs/train/improvement.jsonl` | One line per round: scores, the clue mix used, the change made and why |
| `runs/train/frozen.json` | What the creator knew after round five. The final run cannot change it. |
| `runs/final/final-{1,2,3}.json` | The three finished puzzles, with every guess |
| `runs/final-summary.json`, `runs/baseline-summary.json` | Trained and untrained results |

In the log, a mix such as `[4, 1, 1, 2]` counts clues in this order: headline, sports detail, entertainment detail, current affairs detail. Anyone can solve a headline clue. A detail clue needs the full article, which only that topic's fan has read.

## How the code is organised

| Module | Job |
|---|---|
| `news.py` | Collects dated full articles from News On AIR and The Statesman |
| `creator.py` | Finds answers, checks that each appears in its source, writes clues and polishes the chosen eight |
| `grid.py` | Places eight connected words by backtracking |
| `player.py` | Builds what each reader may see and picks its guesses |
| `referee.py` | Scores guesses and enforces the give-up rules. The only code that sees guesses and answers together. |
| `policy.py` | The learning rule |
| `runner.py` | Training, final and baseline runs, saved progress and logs |
| `llm.py` | The single connection to the models |

| Role | Model |
|---|---|
| Creator | `deepseek/deepseek-v4.1-flash-1214` |
| Player, all three readers | `zai/glm-4.7` |

## Using your own dates or news

Copy `run.example.toml`, set five training dates, three final dates and the submission date, and pass it with `--plan`. Use a new `--out` folder for each experiment.

If a feed is down for four tries, the run stops without saving that day. You can supply your own articles instead with `--news-dir`, a folder holding one `YYYY-MM-DD.jsonl` file per day. Each line needs `title`, `url`, `published_at` with a time zone, `topic` (`sports`, `entertainment`, `current_affairs` or `other`) and a full-text `body`.
