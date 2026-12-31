import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from check_puzzle import check
from crossword.models import CREATOR_MODEL, CRITIC_MODEL, PLAYER_MODEL
from crossword.runner import Plan, State, compare, final, load_plan, train
from crossword.show import build
from crossword.storage import read, write
from tests.test_creator import ANSWERS, article

ROOT = Path(__file__).resolve().parents[1]
PLAN = Plan(
    training=[date(2026, 12, i) for i in range(1, 6)],
    repeats=[[date(2026, 11, i) for i in range(1, 6)]],
    test=[date(2026, 12, i) for i in (6, 7)],
    final=[date(2026, 12, i) for i in (8, 9, 10)],
    submission=date(2026, 12, 11),
)


def words_for(day):
    """Different answers each day, because the creator never repeats one."""
    shift = (day.day * 7 + day.month) % 26
    return [
        "".join(chr((ord(c) - 65 + shift * (k % 2)) % 26 + 65) for k, c in enumerate(a))
        for a in ANSWERS
    ]


class World:
    """Scripted models. The reader solves only clues worded the easy way."""

    def __init__(self):
        self.calls = []

    def ask(self, label, prompt, fields, *, model, validate=None, **options):
        self.calls.append((label, model, prompt))
        rows = getattr(self, label.split("-")[0])(prompt)
        if validate:
            validate(rows)
        return rows

    def draft(self, prompt):
        rows = []
        for a in json.loads(prompt[prompt.rindex("[{") :]):
            word = a["headline"].split()[0]
            code = "".join(f"{ord(c) - 64:02d}" for c in word)
            rows.append(
                dict(
                    source=a["source"],
                    answer=word,
                    fame=str(len(word) % 5 + 1),
                    easy=f"Plain wording for invented item {code}",
                    medium=f"Middling wording for invented item {code}",
                    hard=f"Tricky wording for invented item {code}",
                )
            )
        return rows

    def review(self, prompt):
        return [
            dict(id=e["id"], verdict="ok", fun="3", drop="")
            for e in json.loads(prompt[prompt.rindex("[{") :])
        ]

    def proof(self, prompt):
        entries = json.loads(prompt[prompt.rindex("[{") :])
        return [dict(id=e["id"], problem="none", why="") for e in entries]

    def recall(self, prompt):
        return [dict(kind="full", memory="A vague memory")]

    @staticmethod
    def solve(clue):
        if not clue.startswith("Plain"):
            return ""
        return "".join(chr(int(n) + 64) for n in re.findall("..", clue.split()[-1]))

    def trial(self, prompt):
        entries = json.loads(prompt[prompt.rindex("[{") :])
        return [dict(id=e["id"], answer=self.solve(e["clue"])) for e in entries]

    def scan(self, prompt):
        clues = json.loads(prompt[prompt.index('{"memory"') :])["clues"]
        return [
            dict(word=c["word"], guess=self.solve(c["clue"]), sure="certain")
            for c in clues
        ]

    def reflect(self, prompt):
        n = json.loads(prompt[prompt.index('{"notes') :])["notes so far"]
        return [
            dict(note=t) for t in (n + [f"General lesson number {len(n) + 1}"])[-6:]
        ]


class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        for day in PLAN.training + PLAN.repeats[0] + PLAN.test + PLAN.final:
            stories = [
                article(
                    i, f"{w} opens venue{i} near district{i}", f"Marker{i}."
                ).model_copy(update={"published_at": f"{day}T09:00:00+05:30"})
                for i, w in enumerate(words_for(day))
            ]
            write(
                cls.out / "news" / str(day) / "articles.json",
                [a.model_dump(mode="json", warnings=False) for a in stories],
            )
        cls.world = World()
        with (
            patch("crossword.runner.Gateway", return_value=cls.world),
            patch("crossword.runner.SEARCH", 20),
            patch("crossword.runner.COPIES", {"reader model only": 1, "trained": 2}),
            redirect_stdout(io.StringIO()) as cls.printed,
        ):
            cls.state = train(PLAN, cls.out)
            cls.trained_calls = len(cls.world.calls)
            train(PLAN, cls.out)
            cls.resumed_calls = len(cls.world.calls)
            cls.frozen = (cls.out / "train/creator.json").read_text()
            cls.finals = final(PLAN, cls.out)
            cls.comparison = compare(PLAN, cls.out)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def log(self):
        text = (self.out / "train/improvement.jsonl").read_text()
        return [json.loads(line) for line in text.splitlines()]

    def test_one_command_learns_from_five_rounds(self):
        log = self.log()
        self.assertEqual([e["round"] for e in log], [1, 2, 3, 4, 5])
        self.assertEqual(self.state.round, 5)
        for e in log:
            for part in (
                "scores",
                "expected",
                "learned",
                "notes_added",
                "notes_dropped",
            ):
                self.assertIn(part, e)

    def test_it_discovers_that_plain_wording_gets_solved(self):
        first, last = self.log()[0], self.log()[-1]
        sports, film, affairs = first["expected"].values()
        self.assertTrue(3 < sports < film < affairs < 4)  # Coin flips, minus quitting.
        self.assertIn("test solver", last["learned"][0]["what"])
        plain = "easy"
        self.assertGreater(last["wordings_used"][plain], 3)
        self.assertLess(last["surprise"], 1)

    def test_a_finished_run_resumes_without_new_calls(self):
        self.assertEqual(self.trained_calls, self.resumed_calls)

    def test_final_puzzles_are_valid_and_teach_the_creator_nothing(self):
        for i in (1, 2, 3):
            puzzle = read(self.out / f"final/final-{i}.json")
            self.assertEqual(check(puzzle), [])
            self.assertEqual(puzzle["puzzle_id"], f"final-{i}")
        self.assertEqual((self.out / "train/creator.json").read_text(), self.frozen)

    def test_no_answer_is_used_twice(self):
        used = [
            w["answer"]
            for f in sorted(self.out.glob("train/round-*/result.json"))
            + sorted(self.out.glob("final/work/*/result.json"))
            for w in read(f)["puzzle"]["words"]
        ]
        self.assertEqual(len(used), 64)
        self.assertEqual(len(set(used)), 64)

    def test_comparison_repeats_training_and_reports_uncertainty(self):
        arms = self.comparison["arms"]
        self.assertEqual(set(arms), {"untrained", "reader model only", "trained"})
        self.assertEqual(self.comparison["trainings"], 2)
        # Two days, three readers: a fair number of games on each side.
        self.assertEqual(arms["untrained"]["games"], arms["trained"]["games"])
        self.assertEqual(arms["trained"]["games"], 2 * 3 * 2 * 2)
        trained = arms["trained"]
        self.assertGreater(trained["hits"], arms["untrained"]["hits"])
        self.assertLess(trained["forecast_error"], arms["untrained"]["forecast_error"])
        low, high = trained["miss_reduced_range"]
        self.assertTrue(low <= trained["miss_reduced_by"] <= high)
        self.assertGreater(trained["miss_reduced_by"], 0)
        self.assertEqual(len(trained["by_training"]), 2)

    def test_the_page_shows_the_run_and_cannot_be_broken_by_news_text(self):
        page = build(self.out)
        text = page.read_text()
        data = json.loads(
            re.search(r'type="application/json">(.*?)</script>', text, re.S)[1]
        )
        self.assertEqual(
            [p["puzzle_id"] for p in data["puzzles"]], ["final-1", "final-2", "final-3"]
        )
        self.assertEqual(len(data["log"]), 5)
        self.assertEqual(set(data["compare"]["arms"]), set(self.comparison["arms"]))
        with tempfile.TemporaryDirectory() as tmp:
            puzzle = read(self.out / "final/final-1.json")
            puzzle["words"][0]["clue"] = "</script><script>alert(1)</script>"
            write(Path(tmp) / "final/final-1.json", puzzle)
            self.assertNotIn("<script>alert", build(Path(tmp)).read_text())

    def test_the_player_never_sees_what_the_creator_knows(self):
        answers = {w for d in PLAN.training for w in words_for(d)}
        for label, model, prompt in self.world.calls:
            if label.startswith("scan"):
                self.assertFalse(answers & set(re.findall("[A-Z]{3,}", prompt)))
                for secret in ("https://", "lesson number", "fame", "easy"):
                    self.assertNotIn(secret, prompt)

    def test_each_job_uses_its_own_model(self):
        used = {}
        for label, model, _ in self.world.calls:
            used.setdefault(label.split("-")[0], set()).add(model)
        self.assertEqual(
            used["draft"] | used["proof"] | used["trial"] | used["reflect"],
            {CREATOR_MODEL},
        )
        self.assertEqual(used["review"], {CRITIC_MODEL})
        self.assertEqual(used["recall"] | used["scan"], {PLAYER_MODEL})


class PlanTests(unittest.TestCase):
    def test_the_example_plan_is_valid(self):
        load_plan(ROOT / "plan.toml")

    def test_rejects_reused_or_misplaced_dates(self):
        good = PLAN.model_dump()
        for change in (
            {"training": PLAN.training[:4]},
            {"final": PLAN.training[:1] + PLAN.final[1:]},
            {"test": PLAN.final[:1]},
            {"repeats": [PLAN.training]},
            {"repeats": [PLAN.repeats[0][:4]]},
            {"submission": date(2026, 12, 12)},
        ):
            with self.assertRaises(ValueError):
                Plan(**{**good, **change})

    def test_a_new_creator_knows_nothing(self):
        self.assertEqual(State().notes, ())
        self.assertEqual(State().model().beliefs(), [])


if __name__ == "__main__":
    unittest.main()
