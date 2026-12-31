"""Runs the five training rounds, the frozen final run and the comparison."""

import json
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from random import Random

from pydantic import model_validator

from .creator import finish, gather, trial
from .learner import Clue, ReaderModel, changes
from .llm import Gateway
from .models import LIMITS, MODELS, Puzzle, Record
from .news import collect
from .referee import play, verify
from .show import build
from .storage import digest, read, write

SEED = 42
SEARCH = 160  # Layouts to try per search.
# Puzzles per test day from each trained creator. The untrained one writes as many
# as all the trained ones together, so both sides play the same number of games.
COPIES = 4
READER = {
    "sports_fan": "Sports fan",
    "entertainment_fan": "Entertainment fan",
    "current_affairs_fan": "Current affairs fan",
}


class Plan(Record):
    training: tuple[date, ...]
    repeats: tuple[tuple[date, ...], ...] = ()
    test: tuple[date, ...]
    final: tuple[date, ...]
    submission: date

    @model_validator(mode="after")
    def check_dates(self):
        days = sum(self.repeats, self.training) + self.test + self.final
        if {len(t) for t in (self.training, *self.repeats)} != {5}:
            raise ValueError("Every training run needs five dates")
        if len(self.final) != 3:
            raise ValueError("Use three final dates")
        if len(set(days)) != len(days):
            raise ValueError("Training, test and final dates must all be different")
        if (
            max(days) != self.submission - timedelta(days=1)
            or max(days) not in self.final
        ):
            raise ValueError("The final dates must include the day before submission")
        return self


class State(Record):
    """Everything the creator has learned. Nothing else carries over between days."""

    round: int = 0
    games: tuple[tuple[str, tuple, bool, int], ...] = ()
    used: tuple[str, ...] = ()

    def model(self):
        return ReaderModel(
            [(who, Clue(*c), ok, self.round - n) for who, c, ok, n in self.games]
        )


def load_plan(file):
    with Path(file).open("rb") as f:
        return Plan.model_validate(tomllib.load(f))


def engine_version():
    here = Path(__file__).parent
    return digest({p.name: p.read_text("utf-8") for p in sorted(here.glob("*.py"))})


def lock(path, info):
    """Refuse to mix results from different code, plans or models in one folder."""
    if path.exists():
        if read(path) != info:
            raise ValueError(
                f"{path} belongs to a different run. Use a new --out folder."
            )
    else:
        write(path, info)


def gap(score):
    return max(5 - score, 0, score - 6)


def summarise(scores):
    return {
        "hits": sum(gap(s) == 0 for s in scores),
        "games": len(scores),
        "mean_gap": round(sum(map(gap, scores)) / len(scores), 2),
        "scores": list(scores),
    }


def interval(gains, rounds=5000):
    """A 95% range for the average gain, found by resampling whole days."""
    rnd = Random(SEED)
    n = len(gains)
    means = sorted(sum(rnd.choices(gains, k=n)) / n for _ in range(rounds))
    return [round(means[int(rounds * q)], 2) for q in (0.025, 0.975)]


def run_day(day, name, state, out, folder, copy=0, **options):
    """Write one puzzle, play it as all three readers and save the result."""
    result = folder / "result.json"
    lock(
        folder / "identity.json",
        {
            "name": name,
            "day": str(day),
            "creator": digest(state.model_dump(mode="json")),
            "engine": engine_version(),
            "models": MODELS,
        },
    )
    if result.exists():
        return read(result)
    news_dir = options.pop("news_dir", None)
    articles = collect(day, out / "news" / str(day), news_dir)
    client = Gateway(out / "replies" / str(day), **options)
    pool = trial(gather(articles, client), articles, client)
    made = finish(
        pool,
        state.model(),
        SEED + day.toordinal() + 10_000 * copy,
        SEARCH,
        state.used,
        client,
    )
    with ThreadPoolExecutor(len(LIMITS)) as readers:
        plays = tuple(
            readers.map(lambda who: play(made.words, articles, who, client), LIMITS)
        )
    puzzle = Puzzle(
        puzzle_id=name, news_date=day, grid=made.grid, words=made.words, plays=plays
    )
    verify(puzzle, name)
    write(
        result,
        {
            "puzzle": puzzle.model_dump(mode="json"),
            "clues": [list(c) for c in made.clues],
            "evidence": list(made.evidence),
            "expected": made.forecast,
            "chance_on_target": made.on_target,
            "pool": len(pool),
        },
    )
    return read(result)


def learn(state, result):
    """Turn one round of play into a better creator."""
    puzzle = Puzzle.model_validate(result["puzzle"])
    clues = {w.id: (w.answer, c) for w, c in zip(puzzle.words, result["clues"])}
    games = [
        (
            game.persona,
            tuple(clues[a.word][1]),
            a.guess == clues[a.word][0],
            state.round + 1,
        )
        for game in puzzle.plays
        for a in game.attempts
    ]
    return State(
        round=state.round + 1,
        games=state.games + tuple(games),
        used=state.used + tuple(w.answer for w in puzzle.words),
    )


def scores_of(result):
    return {p["persona"]: p["words_solved"] for p in result["puzzle"]["plays"]}


def entry(before, after, result):
    """One line of the improvement log."""
    scores = scores_of(result)
    expected = result["expected"]
    model = before.model()
    chances = [
        sum(model.chance(who, Clue(*c)) for who in LIMITS) / len(LIMITS)
        for c in result["clues"]
    ]
    return {
        "round": after.round,
        "news_date": result["puzzle"]["news_date"],
        "scores": scores,
        "on_target": [who for who, s in scores.items() if gap(s) == 0],
        "gave_up": [p["persona"] for p in result["puzzle"]["plays"] if p["gave_up"]],
        "expected": expected,
        "surprise": round(sum(abs(scores[w] - expected[w]) for w in scores) / 3, 2),
        "planned": {
            "likely solved": sum(c >= 0.7 for c in chances),
            "toss-ups": sum(0.4 < c < 0.7 for c in chances),
            "likely missed": sum(c <= 0.4 for c in chances),
        },
        "changed": changes(model, after.model()),
        "believes": after.model().beliefs(),
    }


def tell(e):
    """One round in plain words, for the terminal and the readable log."""
    lines = [f"## Round {e['round']}: news of {e['news_date']}", ""]
    plan = ", ".join(f"{n} {kind}" for kind, n in e["planned"].items())
    lines.append(f"The creator planned this mix of clues: {plan}.")
    lines.append("")
    for who, s in e["scores"].items():
        mark = "on target" if gap(s) == 0 else "too hard" if s < 5 else "too easy"
        left = ", gave up" if who in e["gave_up"] else ""
        lines.append(
            f"- {READER[who]} solved {s} of 8, expected {e['expected'][who]} ({mark}{left})"
        )
    lines += ["", "What the creator changed:", ""]
    for m in e["changed"]:
        now = "easier" if m["after"] > 0 else "harder"
        more = "more" if abs(m["after"]) > abs(m["before"]) else "less"
        lines.append(
            f"- Now {more} sure this makes a clue {now}: {m['what']}"
            f" ({m['before']:+} to {m['after']:+})"
        )
    if not e["changed"]:
        lines.append("- Nothing. The games went as its beliefs predicted.")
    return "\n".join(lines)


def train(plan, out, days=None, folder=None, **options):
    """Five rounds: write, watch, learn. Nothing is touched by hand in between."""
    state = State()
    log = []
    folder = folder or out / "train"
    for i, day in enumerate(days or plan.training, 1):
        where = folder / f"round-{i}"
        result = run_day(day, f"train-{i}", state, out, where, **options)
        after = learn(state, result)
        write(where / "creator.json", after.model_dump(mode="json"))
        log.append(entry(state, after, result))
        write(folder / "improvement.jsonl", "".join(json.dumps(e) + "\n" for e in log))
        told = [tell(e) for e in log]
        write(
            folder / "improvement.md", "\n\n".join(["# Improvement log", *told]) + "\n"
        )
        print("\n" + told[-1], flush=True)
        state = after
    lock(folder / "creator.json", state.model_dump(mode="json"))
    return state


def trained(out):
    path = out / "train/creator.json"
    if not path.exists():
        raise ValueError("Run train first")
    return State.model_validate(read(path))


def final(plan, out, **options):
    """Three unseen days. The creator stays frozen and only avoids repeating answers."""
    state = trained(out)
    results = []
    for i, day in enumerate(plan.final, 1):
        name = f"final-{i}"
        r = run_day(day, name, state, out, out / "final/work" / name, **options)
        lock(out / "final" / f"{name}.json", r["puzzle"])
        results.append(r)
        print(
            f"{name} · {day} · solved {scores_of(r)}, expected {r['expected']}",
            flush=True,
        )
        words = tuple(w["answer"] for w in r["puzzle"]["words"])
        state = state.model_copy(update={"used": state.used + words})
    report = summarise([s for r in results for s in scores_of(r).values()])
    write(out / "final/summary.json", report)
    print(f"On target in {report['hits']} of {report['games']} games")
    return report


def compare(plan, out, **options):
    """Did learning help? Repeat the training on other days, then test every creator.

    One training run can be lucky or unlucky. Several show what the method does.
    """
    creators = [trained(out)]
    for i, days in enumerate(plan.repeats, 2):
        print(f"\nTraining run {i}")
        folder = out / "compare" / f"training-{i}"
        creators.append(train(plan, out, days, folder, **options))
    jobs = []
    for day in plan.test:
        for copy in range(COPIES * len(creators)):
            jobs.append(("untrained", 0, copy, day, State()))
        for n, state in enumerate(creators, 1):
            fresh = state.model_copy(update={"used": ()})
            jobs += [("trained", n, copy, day, fresh) for copy in range(COPIES)]

    def one(job):
        arm, n, copy, day, state = job
        name = f"{arm}-{n}-{copy + 1}"
        folder = out / "compare/puzzles" / str(day) / name
        return run_day(day, f"{name}-{day}", state, out, folder, copy, **options)

    results = []
    with ThreadPoolExecutor(4) as pool:
        for job, result in zip(jobs, pool.map(one, jobs)):
            results.append((job, result))
            if len(results) % 20 == 0:
                print(f"{len(results)} of {len(jobs)} puzzles played", flush=True)
    report = weigh(results, plan.test, len(creators))
    write(out / "compare/summary.json", report)
    return report


def weigh(results, days, trainings):
    """Compare the creators day by day, with a range for the average difference."""

    def games(arm, day=None, n=None):
        return [
            (scores_of(r)[who], r["expected"][who])
            for (a, k, _, d, _), r in results
            for who in LIMITS
            if a == arm and day in (None, d) and n in (None, k)
        ]

    measures = {
        "miss": lambda s, e: gap(s),
        "forecast_error": lambda s, e: abs(s - e),
    }

    def average(measure, *which):
        rows = games(*which)
        return sum(measures[measure](*g) for g in rows) / len(rows)

    report = {"days": [str(d) for d in days], "trainings": trainings, "arms": {}}
    for arm in ("untrained", "trained"):
        rows = games(arm)
        a = report["arms"][arm] = {
            "games": len(rows),
            "hits": sum(gap(s) == 0 for s, _ in rows),
            "average_score": round(sum(s for s, _ in rows) / len(rows), 2),
            **{m: round(average(m, arm), 2) for m in measures},
        }
        if arm != "untrained":
            for m in measures:
                gains = [average(m, "untrained", d) - average(m, arm, d) for d in days]
                a[f"{m}_reduced_by"] = round(sum(gains) / len(gains), 2)
                a[f"{m}_reduced_range"] = interval(gains)
            a["by_training"] = [
                round(average("miss", "untrained") - average("miss", arm, None, n), 2)
                for n in range(1, trainings + 1)
            ]
        print(
            f"{arm:<18} on target {a['hits']}/{a['games']}, average miss {a['miss']},"
            f" forecast error {a['forecast_error']}",
            flush=True,
        )
    return report


def run(args):
    out = args.out
    if args.command == "show":
        print(f"Open {build(out)}")
        return
    options = dict(key_file=args.key_file, news_dir=args.news_dir, offline=args.offline)
    if args.command == "try":
        state = trained(out) if args.trained else State()
        kind = "trained" if args.trained else "untrained"
        folder = out / "try" / kind / str(args.date)
        r = run_day(args.date, f"try-{args.date}", state, out, folder, **options)
        for w in r["puzzle"]["words"]:
            print(f"  {w['id']:<4}{w['answer']:<11}{w['clue']}")
        print("  solved", scores_of(r), "expected", r["expected"])
        return
    plan = load_plan(args.plan)
    lock(
        out / "experiment.json",
        {
            "plan": plan.model_dump(mode="json"),
            "engine": engine_version(),
            "models": MODELS,
        },
    )
    {"train": train, "final": final, "compare": compare}[args.command](
        plan, out, **options
    )
    print(f"\nOpen {build(out)} to play the puzzles and see what was learned")
