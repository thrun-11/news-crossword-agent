"""Runs the five training rounds, the frozen final run and the comparison."""

import json
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from random import Random

from pydantic import model_validator

from .coach import reflect
from .creator import draft, finish, review, trial
from .learner import Clue, ReaderModel
from .llm import Gateway
from .models import LIMITS, MODELS, Puzzle, Record
from .news import collect
from .referee import play, verify
from .show import build
from .storage import digest, read, write

SEED = 42
SEARCH = 160  # Layouts to try per search.
ARMS = ("untrained", "reader model only", "notes only", "trained")


class Plan(Record):
    training: tuple[date, ...]
    test: tuple[date, ...]
    final: tuple[date, ...]
    submission: date

    @model_validator(mode="after")
    def check_dates(self):
        days = self.training + self.test + self.final
        if len(self.training) != 5 or len(self.final) != 3:
            raise ValueError("Use five training dates and three final dates")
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
    notes: tuple[str, ...] = ()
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


def run_day(day, name, state, out, folder, **options):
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
    pool = review(draft(articles, state.notes, client), client)
    pool = trial(pool, articles, client)
    made = finish(
        pool, state.model(), SEED + day.toordinal(), SEARCH, state.used, client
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


class Made:
    """The saved puzzle in the shape the coach reads."""

    def __init__(self, result):
        self.puzzle = Puzzle.model_validate(result["puzzle"])
        self.words = self.puzzle.words
        self.clues = [Clue(*c) for c in result["clues"]]


def learn(state, result, client):
    """Turn one round of play into a better creator."""
    made = Made(result)
    games = [
        (game.persona, tuple(clue), attempt.guess == word.answer, state.round + 1)
        for game in made.puzzle.plays
        for attempt in game.attempts
        for word, clue in zip(made.words, made.clues)
        if attempt.word == word.id
    ]
    return State(
        round=state.round + 1,
        notes=reflect(list(state.notes), made, made.puzzle.plays, client),
        games=state.games + tuple(games),
        used=state.used + tuple(w.answer for w in made.words),
    )


def scores_of(result):
    return {p["persona"]: p["words_solved"] for p in result["puzzle"]["plays"]}


def entry(before, after, result):
    """One line of the improvement log."""
    scores = scores_of(result)
    expected = result["expected"]
    levels = [c[-1] for c in result["clues"]]
    return {
        "round": after.round,
        "news_date": result["puzzle"]["news_date"],
        "scores": scores,
        "on_target": [who for who, s in scores.items() if gap(s) == 0],
        "gave_up": [p["persona"] for p in result["puzzle"]["plays"] if p["gave_up"]],
        "expected": expected,
        "surprise": round(sum(abs(scores[w] - expected[w]) for w in scores) / 3, 2),
        "wordings_used": {v: levels.count(v) for v in ("easy", "medium", "hard")},
        "learned": after.model().beliefs(),
        "notes_added": [n for n in after.notes if n not in before.notes],
        "notes_dropped": [n for n in before.notes if n not in after.notes],
    }


def tell(e):
    """What to watch while it runs."""
    short = {w: w.removesuffix("_fan").replace("_", " ") for w in LIMITS}
    print(f"\nRound {e['round']} · news of {e['news_date']}")
    for who, s in e["scores"].items():
        mark = (
            "on target"
            if who in e["on_target"]
            else "too hard"
            if s < 5
            else "too easy"
        )
        quit = ", gave up" if who in e["gave_up"] else ""
        print(
            f"  {short[who]:<16} solved {s}, expected {e['expected'][who]} ({mark}{quit})"
        )
    for b in e["learned"][:3]:
        print(
            f"  learned: {b['what']} makes a clue {'easier' if b['effect'] > 0 else 'harder'}"
        )
    for n in e["notes_added"]:
        print(f"  new note: {n}")


def train(plan, out, **options):
    state = State()
    log = []
    folder = out / "train"
    for i, day in enumerate(plan.training, 1):
        where = folder / f"round-{i}"
        result = run_day(day, f"train-{i}", state, out, where, **options)
        saved = where / "creator.json"
        if saved.exists():
            after = State.model_validate(read(saved))
        else:
            keys = {k: v for k, v in options.items() if k != "news_dir"}
            after = learn(state, result, Gateway(out / "replies" / str(day), **keys))
            write(saved, after.model_dump(mode="json"))
        log.append(entry(state, after, result))
        write(folder / "improvement.jsonl", "".join(json.dumps(e) + "\n" for e in log))
        tell(log[-1])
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
    """Did learning help, and which part? Four creators, same unseen days."""
    full = trained(out)
    creators = {
        "untrained": State(),
        "reader model only": State(games=full.games, round=full.round),
        "notes only": State(notes=full.notes),
        "trained": State(games=full.games, notes=full.notes),
    }

    def one(job):
        arm, day = job
        folder = out / "compare" / arm.replace(" ", "-") / str(day)
        return run_day(day, f"{arm}-{day}", creators[arm], out, folder, **dict(options))

    jobs = [(arm, day) for day in plan.test for arm in ARMS]
    with ThreadPoolExecutor(3) as pool:
        results = dict(zip(jobs, pool.map(one, jobs)))
    report = {"days": [str(d) for d in plan.test], "arms": {}}

    def misses_by_day(arm):
        return [
            sum(map(gap, scores_of(results[arm, d]).values())) / 3 for d in plan.test
        ]

    baseline = misses_by_day(ARMS[0])
    for arm in ARMS:
        rows = [results[arm, day] for day in plan.test]
        scores = [s for r in rows for s in scores_of(r).values()]
        misses = [abs(scores_of(r)[w] - r["expected"][w]) for r in rows for w in LIMITS]
        report["arms"][arm] = {
            **summarise(scores),
            "mean_score": round(sum(scores) / len(scores), 2),
            "mean_surprise": round(sum(misses) / len(misses), 2),
        }
        a = report["arms"][arm]
        if arm != ARMS[0]:
            gains = [b - m for b, m in zip(baseline, misses_by_day(arm))]
            a["improvement"] = round(sum(gains) / len(gains), 2)
            a["interval"] = interval(gains)
        change = (
            f", closer by {a['improvement']} {a['interval']}" if arm != ARMS[0] else ""
        )
        print(
            f"{arm:<18} on target {a['hits']}/{a['games']}, "
            f"average miss {a['mean_gap']}{change}",
            flush=True,
        )
    write(out / "compare/summary.json", report)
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
