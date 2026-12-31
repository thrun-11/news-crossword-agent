import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from check_puzzle import check
from crossword.creator import ground, leaks, tokens
from crossword.grid import Placement, build, legal, place
from crossword.llm import Gateway, response_items
from crossword.models import (
    CREATOR_MODEL,
    PLAYER_MODEL,
    TOPICS,
    Article,
    Attempt,
    Puzzle,
)
from crossword.news import parse_post, select
from crossword.player import board_view, pick, reading
from crossword.policy import START, decide
from crossword.referee import replay, verify
from crossword.runner import Plan, evaluate, load_plan, train
from crossword.storage import read, write

ROOT = Path(__file__).resolve().parents[1]
DAY = date(2026, 12, 10)
PAIRS = [
    ("ROCKETS", "LORING"),
    ("COMET", "MAVREN"),
    ("TOWER", "BRENOR"),
    ("EAGLE", "VESPAR"),
    ("BUDGET", "MEDAL"),
    ("SINGER", "TRAILER"),
    ("TENANT", "STREAM"),
    ("AIRPORT", "TRACK"),
    ("COACH", "WICKET"),
    ("FERRY", "MERGER"),
    ("STADIUM", "TENNIS"),
    ("KOLKATA", "COAST"),
    ("MUSEUM", "SPORT"),
    ("CINEMA", "ALBUM"),
    ("SQUASH", "RIVERS"),
]


def articles(day=DAY):
    rows = []
    for i, (h, b) in enumerate(PAIRS):
        rows.append(
            Article(
                title=f"{h} makes news in district{i}",
                url=f"https://news.test/{day}/{i}",
                topic=TOPICS[i % 3],
                published_at=datetime.fromisoformat(f"{day}T16:00:00+05:30"),
                body=f"The guest was {b}. "
                + "A fictional report for this unit test. " * 6
                + f"marker{i}",
            )
        )
    return rows


def sample():
    p = read(ROOT / "sample_puzzle.json")
    for w in p["words"]:
        w["source"]["url"] = w["source"]["url"].replace("example.com", "news.test")
    return Puzzle.model_validate(p)


class Scripted:
    """Scripted outputs solely for plumbing tests, never loaded by the CLI."""

    def __init__(self):
        self.calls = []
        self.models = {}

    def ask(self, label, prompt, fields, *, validate=None, **options):
        self.calls.append((label, prompt))
        self.models.setdefault(label.split("-")[0], set()).add(options["model"])
        out = []
        if label.startswith("creator-"):
            for row in json.loads(prompt.split("Articles follow.\n")[1]):
                for term in [
                    row["headline"].split()[0],
                    row["body"].split()[3].rstrip("."),
                ]:
                    out.append(
                        dict(
                            source=row["source"],
                            answer=term,
                            clue="Guest from this fictional report",
                        )
                    )
        elif label == "editor":
            for row in json.loads(prompt[prompt.index("[{") :]):
                out.append(dict(id=row["id"], clue="Guest from this fictional report"))
        elif label.startswith("player-"):
            for clue in json.loads(prompt[prompt.index('{"reader"') :])["clues"]:
                out.append(dict(word=clue["id"], guess=""))
        if validate:
            validate(out)
        return out


class EngineTests(unittest.TestCase):
    def test_sample_and_thresholds(self):
        p = sample()
        verify(p, "final-1")
        self.assertEqual([g.words_solved for g in p.plays], [5, 6, 5])
        self.assertEqual([g.gave_up for g in p.plays], [True, False, False])
        for game in p.plays:
            got, streak = replay(p.words, game.persona, game.attempts)
            self.assertEqual(got, game)
            self.assertEqual(
                streak,
                {"sports_fan": 3, "entertainment_fan": 2, "current_affairs_fan": 3}[
                    game.persona
                ],
            )
        with self.assertRaises(ValueError):
            verify(p, "final-2")

    def test_blank_reset_and_extra_attempt(self):
        p = sample()

        def attempt(i, ok=False):
            w = p.words[i]
            return Attempt(word=w.id, guess=w.answer if ok else "")

        tries = [
            attempt(0),
            attempt(1),
            attempt(2, True),
            attempt(3),
            attempt(4),
            attempt(5),
        ]
        game, streak = replay(p.words, "sports_fan", tries)
        self.assertTrue(game.gave_up)
        self.assertEqual((game.words_solved, streak), (1, 3))
        for bad in ([], tries[:-1], tries + [attempt(6)], [attempt(0)] * 3):
            with self.assertRaises(ValueError):
                replay(p.words, "sports_fan", bad)

    def test_isolation(self):
        p = sample()
        board = board_view(p.words)
        self.assertFalse(hasattr(board[0], "answer"))
        view = reading(articles(), "sports_fan")
        for i, row in enumerate(view):
            self.assertNotIn("url", row)
            self.assertEqual("body" in row, i % 3 == 0)
        self.assertNotIn("marker1 ", str(view))
        self.assertNotIn("MAVREN", str(view))
        self.assertIn("LORING", str(view))

    def test_crossing_filter(self):
        b = board_view(sample().words)
        guesses = [
            Attempt(word="3A", guess="CLOUD"),
            Attempt(word="4D", guess="BUDGET"),
        ]
        self.assertEqual(pick(b, guesses, set(), {(3, 1): "A"}).word, "4D")
        self.assertEqual(pick(b, guesses, {"4D"}, {(3, 1): "A"}).guess, "")

    def test_sources(self):
        a = articles()[0]
        self.assertTrue(leaks("ART", "A-R-T form"))
        self.assertFalse(leaks("TEAM", "Night game winners"))
        row = {"answer": "LORING", "clue": "Guest in a news report"}
        self.assertIsNone(ground(row, a, {"LORING"}))
        self.assertIsNone(ground(dict(row, answer="INVENTED"), a, set()))
        self.assertEqual(ground(row, a, tokens(a.title)).bucket, 1)
        self.assertEqual(ground(dict(row, answer="ROCKETS"), a, set()).bucket, 0)
        with self.assertRaises(ValueError):
            select(date(2026, 12, 11), articles())
        with self.assertRaises(ValueError):
            select(DAY, [a] * 12)

    def test_publication_date(self):
        row = dict(
            date_gmt="2026-12-14T19:00:00",
            link="https://newsonair.gov.in/story/",
            content=dict(rendered="<p>" + "An authentic report. " * 20 + "</p>"),
            title=dict(rendered="Local team wins trophy"),
            categories=[11],
        )
        art = parse_post(row, "www.newsonair.gov.in")
        self.assertEqual(str(art.source().published_date), "2026-12-15")
        self.assertEqual(art.topic, "sports")
        row["content"]["protected"] = True
        self.assertIsNone(parse_post(row, "www.newsonair.gov.in"))

    def test_grid_and_contacts(self):
        pool = []
        for art in articles():
            i = int(art.url.rsplit("/", 1)[1])
            for word in PAIRS[i]:
                pool.append(
                    ground(
                        {"answer": word, "clue": "This is an invented report"},
                        art,
                        set(),
                    )
                )
        a = build(pool, START, seed=9)
        self.assertEqual(a, build(pool, START, seed=9))
        self.assertEqual(a.mix, START)
        self.assertEqual(len(set(w.source.url for w in a.words)), 8)
        first = Placement(0, 0, 0, pool[0])
        board = place({}, first)
        self.assertEqual(legal(board, first), -1)
        self.assertEqual(legal(board, Placement(1, 0, 0, pool[1])), -1)
        self.assertEqual(legal(board, Placement(0, 7, 0, pool[1])), -1)
        self.assertEqual(legal(board, Placement(0, 0, 1, pool[1])), -1)
        with self.assertRaises(ValueError):
            build(pool[:6], START)

    def test_policy(self):
        mix = (4, 1, 1, 2)
        self.assertEqual(decide(mix, mix, [4, 6, 7])[0], (4, 2, 1, 1))
        self.assertEqual(decide(mix, mix, [5, 6, 5])[0], mix)
        self.assertEqual(decide(mix, (5, 1, 1, 1), [1, 2, 3])[0], mix)
        for s in range(9):
            q, _ = decide(START, START, [s] * 3)
            self.assertTrue(min(q) >= 0 and sum(q) == 8)
            self.assertLessEqual(sum(abs(x - y) for x, y in zip(START, q)), 2)

    def test_plan(self):
        plan = load_plan(ROOT / "run.example.toml")
        for final in [
            plan.final[:2],
            plan.training[:1] + plan.final[1:],
            plan.training,
        ]:
            with self.assertRaises(ValueError):
                Plan(training=plan.training, final=final, submission=plan.submission)
        with self.assertRaises(ValueError):
            Plan(training=plan.training, final=plan.final, submission=date(2027, 1, 1))

    def test_response_shape(self):
        self.assertEqual(
            response_items('{"items":[{"word":"3A","guess":""}]}', ("word", "guess"))[
                0
            ]["word"],
            "3A",
        )
        with self.assertRaises(ValueError):
            response_items('{"items":[{"answer":"LEAK"}]}', ("word", "guess"))
        with self.assertRaises(RuntimeError):
            Gateway(Path("missing"), offline=True).ask(
                "x", "x", ("id",), model="maker/one", thinking=False, limit=1
            )

    def test_full_run_with_resume(self):
        plan = load_plan(ROOT / "run.example.toml")
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            out = Path(tmp)
            for day in plan.training + plan.final:
                write(
                    out / f"{day}.jsonl",
                    "".join(a.model_dump_json() + "\n" for a in articles(day)),
                )
            fake = Scripted()
            with patch("crossword.runner.Gateway", return_value=fake):
                mix = train(plan, out, news_dir=out)
                self.assertNotEqual(mix, START)
                self.assertFalse((out / "work").exists())
                self.assertEqual(
                    len((out / "train/improvement.jsonl").read_text().splitlines()), 5
                )
                count = len(fake.calls)
                self.assertEqual(train(plan, out, news_dir=out), mix)
                self.assertEqual(len(fake.calls), count)
                with self.assertRaises(ValueError):
                    evaluate(plan, out, baseline=True, news_dir=out)
                report = evaluate(plan, out, news_dir=out)
                self.assertEqual(report["metrics"]["games"], 9)
                self.assertTrue(
                    all(tuple(r["requested"]) == mix for r in report["days"])
                )
                self.assertEqual(fake.models["player"], {PLAYER_MODEL})
                self.assertEqual(fake.models["creator"], {CREATOR_MODEL})
                self.assertEqual(fake.models["editor"], {CREATOR_MODEL})
                frozen = read(out / "train/frozen.json")
                baseline = evaluate(plan, out, baseline=True, news_dir=out)
                self.assertEqual(len(baseline["paired_gap_reduction"]), 3)
                self.assertEqual(read(out / "train/frozen.json"), frozen)
                for i in range(1, 4):
                    data = read(out / f"final/final-{i}.json")
                    self.assertEqual(check(data), [])
                    self.assertEqual(data["puzzle_id"], f"final-{i}")
                for label, prompt in fake.calls:
                    if label.startswith("player-"):
                        self.assertNotIn('"answer":', prompt)
                        self.assertNotIn("https://", prompt)
                        self.assertNotIn("words_solved", prompt)
                        self.assertNotIn("target score", prompt)
