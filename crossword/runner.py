"""Run one development game or an immutable five-plus-three experiment."""

import json
from datetime import date
from pathlib import Path

import tomllib
from pydantic import model_validator

from .creator import edit_clues, propose
from .grid import build
from .llm import Gateway
from .models import LIMITS, MODELS, Puzzle, Record
from .news import collect
from .policy import START, decide, gap, metrics
from .referee import play, replay, verify
from .storage import digest, read, write

SEED = 42


class Plan(Record):
    training: tuple[date, ...]
    final: tuple[date, ...]
    submission: date

    @model_validator(mode="after")
    def validate_dates(self):
        all_days = self.training + self.final
        if len(self.training) != 5 or len(self.final) != 3 or len(set(all_days)) != 8:
            raise ValueError(
                "Use five training dates and three different unseen final dates"
            )
        if (
            max(all_days) >= self.submission
            or (self.submission - max(self.final)).days != 1
        ):
            raise ValueError(
                "Final dates must include the day before submission and all dates must precede it"
            )
        return self


def load_plan(file):
    with file.open("rb") as f:
        return Plan.model_validate(tomllib.load(f))


def engine_version():
    return digest(
        {
            p.name: p.read_text(encoding="utf-8")
            for p in sorted(Path(__file__).parent.glob("*.py"))
        }
    )


def lock(path, info):
    if path.exists():
        if read(path) != info:
            raise ValueError(
                f"Run identity changed at {path}. Use a new --out directory."
            )
    else:
        write(path, info)


def run_day(
    day,
    puzzle_id,
    mix,
    folder,
    *,
    key_file=None,
    news_dir=None,
    offline=False,
    client=None,
    news_cache=None,
):
    folder.mkdir(parents=True, exist_ok=True)
    store = news_cache or folder
    if offline and not (store / "articles.json").exists() and not news_dir:
        raise ValueError("No cached news in offline mode")
    articles = collect(day, store, news_dir)
    lock(
        folder / "identity.json",
        dict(
            puzzle_id=puzzle_id,
            date=str(day),
            mix=list(mix),
            articles=digest([a.model_dump(mode="json") for a in articles]),
            model=MODELS,
            engine=engine_version(),
            seed=SEED,
        ),
    )
    result = folder / "complete.json"
    if result.exists():
        saved = read(result)
        puzzle = Puzzle.model_validate(saved["puzzle"])
        verify(puzzle, puzzle_id)
        if puzzle.news_date != day:
            raise ValueError("Checkpoint date mismatch")
        return puzzle, tuple(saved["actual"])
    if client is None:
        client = Gateway(folder / "responses", key_file, offline)
    # A baseline uses exactly the same saved candidate responses as the final run.
    proposer = Gateway(store / "responses", offline=True) if news_cache else client
    candidates = propose(articles, proposer)
    solution = build(candidates, mix, SEED)
    words = edit_clues(solution, articles, client)
    lock(
        folder / "locked-board.json",
        dict(
            grid=list(solution.grid), words=[w.model_dump(mode="json") for w in words]
        ),
    )
    write(
        folder / "evidence.json",
        [
            {
                "id": w.id,
                "bucket": c.bucket,
                "evidence": c.evidence,
                "url": w.source.url,
            }
            for w, c in zip(words, solution.candidates)
        ],
    )
    games = tuple(play(words, articles, who, client) for who in LIMITS)
    puzzle = Puzzle(
        puzzle_id=puzzle_id, news_date=day, grid=solution.grid, words=words, plays=games
    )
    verify(puzzle, puzzle_id)
    write(
        result,
        {
            "puzzle": puzzle.model_dump(mode="json"),
            "actual": solution.mix,
            "candidate_count": len(candidates),
        },
    )
    return puzzle, solution.mix


def summary(puzzle):
    scores = {p.persona: p.words_solved for p in puzzle.plays}
    return dict(
        news_date=str(puzzle.news_date),
        scores=scores,
        gave_up={p.persona: p.gave_up for p in puzzle.plays},
        streaks={
            p.persona: replay(puzzle.words, p.persona, p.attempts)[1]
            for p in puzzle.plays
        },
        gaps={p: gap(s) for p, s in scores.items()},
    )


def feedback(puzzle, mix, actual, i):
    record = summary(puzzle)
    nxt, reason = decide(mix, actual, [record["scores"][who] for who in LIMITS])
    record.update(round=i, requested=mix, actual=actual, next_mix=nxt, reason=reason)
    return record


def train(plan, out, **opts):
    mix = START
    entries = []
    train_dir = out / "train"
    for i, day in enumerate(plan.training, 1):
        puzzle, actual = run_day(
            day, f"train-{i}", mix, train_dir / f"round-{i}", **opts
        )
        record = feedback(puzzle, mix, actual, i)
        nxt, reason = record["next_mix"], record["reason"]
        entries.append(record)
        write(
            train_dir / "improvement.jsonl",
            "".join(json.dumps(e) + "\n" for e in entries),
        )
        write(train_dir / f"policy-{i}.json", dict(round=i, mix=nxt, model=MODELS))
        print(day, record["scores"], reason, flush=True)
        mix = nxt
    lock(train_dir / "frozen.json", {"mix": list(mix), "model": MODELS, "round": 5})
    return mix


def evaluate(plan, out, baseline=False, **opts):
    snapshot = read(out / "train" / "frozen.json")
    if (
        snapshot != read(out / "train" / "policy-5.json")
        or snapshot["round"] != 5
        or snapshot["model"] != MODELS
    ):
        raise ValueError("Training snapshot mismatch")
    mode = "baseline" if baseline else "final"
    if baseline and not (out / "final-summary.json").is_file():
        raise ValueError("Complete all final puzzles before a baseline run")
    mix = START if baseline else tuple(snapshot["mix"])
    records = []
    scores = []
    for i, day in enumerate(plan.final, 1):
        ident = f"{mode}-{i}"
        news_cache = out / "work" / f"final-{i}" if baseline else None
        puzzle, actual = run_day(
            day, ident, mix, out / "work" / ident, news_cache=news_cache, **opts
        )
        lock(out / mode / f"{ident}.json", puzzle.model_dump(mode="json"))
        s = summary(puzzle)
        scores.extend(s["scores"].values())
        records.append(dict(s, requested=mix, actual=actual))
        print(day, s["scores"], flush=True)
    report = dict(days=records, metrics=metrics(scores))
    if baseline:
        final = read(out / "final-summary.json")
        report["paired_gap_reduction"] = [
            {k: b["gaps"][k] - f["gaps"][k] for k in LIMITS}
            for b, f in zip(records, final["days"])
        ]
    write(out / f"{mode}-summary.json", report)
    print(report["metrics"])
    return report


def run(args):
    out = args.out
    opts = dict(key_file=args.key_file, news_dir=args.news_dir, offline=args.offline)
    if args.command == "dev":
        if len(args.date) != len(set(args.date)):
            raise ValueError("Development dates must be distinct")
        if (out / "experiment.json").exists():
            reserved = read(out / "experiment.json")["plan"]
            if any(
                str(day) in reserved["training"] + reserved["final"]
                for day in args.date
            ):
                raise ValueError("This date belongs to the official experiment")
        mix = START
        for i, day in enumerate(args.date, 1):
            where = out / "dev" / str(day)
            p, actual = run_day(day, "development", mix, where, **opts)
            record = feedback(p, mix, actual, i)
            write(where / "puzzle.json", p.model_dump(mode="json"))
            write(where / "feedback.json", record)
            print(where / "puzzle.json", record["scores"], record["reason"], flush=True)
            mix = record["next_mix"]
        return
    plan = load_plan(args.plan)
    for day in plan.training + plan.final:
        if (out / "dev" / str(day)).exists():
            raise ValueError(
                f"{day} is a development date. Keep all experiment days separate."
            )
    identity = {
        "plan": plan.model_dump(mode="json"),
        "engine": engine_version(),
        "model": MODELS,
        "seed": SEED,
        "news_dir": str(args.news_dir.resolve()) if args.news_dir else None,
    }
    if args.command != "train" and not (out / "experiment.json").exists():
        raise ValueError("Run train first")
    lock(out / "experiment.json", identity)
    if args.command == "train":
        train(plan, out, **opts)
    else:
        evaluate(plan, out, baseline=args.command == "baseline", **opts)
